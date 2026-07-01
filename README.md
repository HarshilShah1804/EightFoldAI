# Multi-Source Candidate Data Transformer

A robust, enterprise-grade data transformation pipeline designed to ingest, normalize, deduplicate, merge, and project candidate profiles from structured and unstructured sources. Built for the Eightfold Engineering Intern Assignment.

---

## 🧬 Pipeline Architecture & Flow

The pipeline is split into four distinct, decoupled phases:

```mermaid
graph TD
    A[Raw Inputs: CSV, JSON, TXT, GitHub URL] --> B[1. Ingestion & Parsing Layer]
    B --> C[2. Normalization Layer: Phone, Dates, Skills]
    C --> D[3. Entity Resolution & Profile Merger]
    D --> E[4. Runtime Projection Layer]
    E --> F[5. Output Schema Validator]
    F --> G[Projected Validated JSON]
```

1. **Ingestion & Parsing Layer**: Custom parsers extract candidate info from diverse sources:
   - **Recruiter CSV Export**: Column mapping extracts name, email, phone, location, skills, and current role.
   - **ATS JSON Blob**: Recursively searches the tree to find nested attributes matching candidate schema fields.
   - **Recruiter Notes (TXT/MD)**: Standardizes unstructured notes, splits multiple candidates using delimiters, and extracts fields using custom NLP-based regex, headers, and keyword mapping.
   - **GitHub Profile (URL)**: Scrapes the GitHub public API to extract profile info, public repositories, per-repo language breakdowns, and project complexity scoring. Optionally enhanced by LLM assessment (see below).
2. **Normalization Layer**: Standardizes fields to target structures:
   - **Phones**: Normalized to E.164 (e.g. `+14155550199`).
   - **Dates**: Normalized to YYYY-MM (e.g. `2021-05`), handling "Present" and relative date terms.
   - **Countries**: Mapped to ISO-3166 alpha-2 country codes.
   - **Skills**: Merged to canonical tech terminology using a predefined dictionary.
3. **Entity Resolution & Profile Merger**:
   - Identifies candidate matches across files based on matching emails, matching phone numbers, or matching name + social media URLs.
   - Resolves conflicts by picking the highest-confidence source and merging skill lists.
   - Merges work histories, removing duplicate overlapping jobs and calculating net years of experience.
4. **Runtime Projection Layer**:
   - Remaps keys, includes/omits specific fields, toggles metadata (provenance/confidence), and applies missing-value policies (`null`, `omit`, or `error`).
5. **Output Schema Validator**:
   - Generates a dynamic JSON Schema matching the selected projection configuration at runtime, validating candidates against it via `jsonschema`.

---

## 🚀 Setup & Installation

Ensure you have Python 3.9+ installed.

1. Clone the repository:
   ```bash
   git clone https://github.com/<YourUsername>/EightFoldAI.git
   cd EightFoldAI
   ```

2. Install the required dependencies:
   ```bash
   pip install -r requirements.txt
   ```

---

## 💻 Running the CLI

The pipeline is driven entirely by a lightweight, flexible Command Line Interface.

```bash
python3 -m candidate_transformer.cli \
  --inputs <input_files> \
  --github <github_urls_or_usernames> \
  --config <projection_config_json> \
  --output <output_json_path>
```

### Options:
* `-i`, `--inputs`: List of input files or wildcard search paths (e.g. `sample_inputs/recruiter_export.csv` `sample_inputs/*.json`).
* `-g`, `--github`: GitHub profile URLs or usernames to scrape (e.g. `https://github.com/octocat` or `octocat`). Can specify multiple.
* `-c`, `--config`: Path to the runtime projection config JSON.
* `-o`, `--output`: Path to write the projected candidate JSON output. If omitted, prints directly to stdout.

> **Note:** At least one of `--inputs` or `--github` is required. They can be used together for multi-source fusion.

### Example Run:
Ingest the default sample data and project using the default config:
```bash
python3 -m candidate_transformer.cli \
  -i sample_inputs/recruiter_export.csv sample_inputs/ats_data.json sample_inputs/recruiter_notes.txt \
  -c sample_inputs/default_config.json \
  -o sample_inputs/output.json
```

### GitHub-Only Example:
Scrape a GitHub profile and produce a candidate profile:
```bash
python3 -m candidate_transformer.cli \
  -g https://github.com/octocat \
  -c sample_inputs/default_config.json \
  -o sample_inputs/github_output.json
```

### Multi-Source Fusion Example:
Combine file-based and GitHub sources:
```bash
python3 -m candidate_transformer.cli \
  -i sample_inputs/recruiter_export.csv sample_inputs/ats_data.json \
  -g octocat torvalds \
  -c sample_inputs/default_config.json \
  -o sample_inputs/fused_output.json
```

---

## ⚙️ Projection Configuration Reference

The behavior of the projection layer is controlled by a JSON config file. Below is an example matching the default setup:

```json
{
  "fields": {
    "full_name": "name",
    "emails": "contact_emails",
    "phones": "contact_phones",
    "skills": "skills_list",
    "experience": "work_history",
    "education": "education_history",
    "location": "location",
    "links": "social_links",
    "headline": "tagline",
    "years_experience": "total_years_exp",
    "github_analysis": "github_profile_analysis"
  },
  "include_provenance": true,
  "include_confidence": true,
  "missing_value_handling": "null"
}
```

### Configuration Options:
* `fields`: Dictionary mapping the canonical schema fields (keys) to their projected output key names. If a canonical field is left out of this dictionary, it will be omitted from the output.
* `include_provenance`: Boolean. If true, appends a `provenance` trace metadata list to each candidate.
* `include_confidence`: Boolean. If true, includes confidence scores for individual fields (inside lists like skills) and the overall candidate profile confidence score.
* `missing_value_handling`: String policy:
  - `"null"`: Fills missing or empty fields with `null` (or empty lists `[]`/`{}`).
  - `"omit"`: Removes the missing/empty fields from the output dictionary.
  - `"error"`: Aborts the pipeline execution and raises a ValueError if any selected field is missing.

---

## 🧪 Running the Test Suite

The project includes a robust, high-coverage unit and integration test suite.

Run all tests:
```bash
python3 -m unittest discover -s tests -v
```

The tests cover:
* E.164 phone and country normalization.
* Non-overlapping experience interval math.
* Parsers (CSV, JSON, TXT, GitHub).
* GitHub username extraction from various URL formats.
* Complexity scoring heuristics (trivial → highly_complex).
* Entity resolution rules & conflict resolution.
* GitHub + CSV multi-source merging.
* Projection policies and dynamic schema validator.

---

## 🐙 GitHub Profile Analysis

The GitHub parser is a unique, differentiating feature of this pipeline. It goes beyond simple profile scraping:

### What It Extracts
| Data Point | Source | Method |
|---|---|---|
| Name, bio, email, location | `/users/{username}` | API profile |
| Skills (languages) | `/repos/{user}/{repo}/languages` | Language bytes aggregation |
| Skills (frameworks) | Repo topics | Keyword matching |
| Repository list | `/users/{username}/repos` | API (paginated, owner-only) |
| Project complexity | Multi-factor heuristic | See below |
| LLM assessment | OpenAI API (optional) | GPT-4o-mini prompt |

### Complexity Scoring
Each repository is scored on 8 weighted factors:

| Factor | Weight | Signal |
|---|---|---|
| Repository size (KB) | 20% | Logarithmic scale |
| Estimated file count | 20% | Size / avg file size |
| Language diversity | 15% | Number of distinct languages |
| Stars | 10% | Community validation |
| Forks | 10% | Adoption signal |
| Topics/tags | 10% | Project maturity |
| Community signals | 10% | Wiki, Pages, issues |
| Description quality | 5% | Length and detail |

Scores map to labels: `trivial` (0–0.3) → `simple` (0.3–0.5) → `moderate` (0.5–0.7) → `complex` (0.7–0.85) → `highly_complex` (0.85–1.0).

### Optional LLM Enhancement
Set `OPENAI_API_KEY` to enable GPT-4o-mini assessments for non-trivial repos. The LLM provides a one-sentence qualitative judgment of project complexity and sophistication.

### Authentication
- **Unauthenticated**: 60 requests/hour (sufficient for ~2 profiles)
- **Authenticated**: Set `GITHUB_TOKEN` env var for 5,000 requests/hour

---

## 📄 One-Page Design Document

The technical design document detailing the pipeline architecture, confidence scoring formulas, and edge-case handling is compiled in the repository root as:
* **[Harshil_Shah_harshil.s@iitgn.ac.in_Eightfold.pdf](file:///home/harshil-shah/EightFoldAI/Harshil_Shah_harshil.s@iitgn.ac.in_Eightfold.pdf)**

If you wish to modify the design document contents in `design_doc.md` and re-compile the PDF, you can run the compiler script:
```bash
python3 generate_pdf_one_page.py
```
