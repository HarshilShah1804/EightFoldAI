# Technical Design: Multi-Source Candidate Data Transformer
**Candidate:** Harshil Shah  
**Email:** harshil.s@iitgn.ac.in  
**Role:** Engineering Intern Assignment (Jul–Dec 2026)

---

## 1. Pipeline & System Architecture

The Multi-Source Candidate Data Transformer is built as a modular, deterministic pipeline designed for scalability, traceability, and robust error handling. The architecture maintains a strict unidirectional data flow:

```mermaid
graph TD
    A[Raw Sources: CSV, JSON, TXT, GitHub URL] --> B[Parser Layer]
    B -->|Raw Records + Provenance| C[Merge Layer]
    C -->|Entity Resolution & Conflict Resolution| D[Internal Canonical Record]
    D -->|Configuration & Rules| E[Projection Layer]
    E -->|Projected Output| F[Validation Layer]
    F -->|Validated Output JSON / Validation Report| G[CLI / Streamlit UI Output]
```

### Key Architectural Layers:
1. **Parser Layer**: Ingests raw data from various source types. Each parser converts its specific format (CSV, JSON, plain text, and public GitHub profile URLs) into a unified list of raw, unmerged candidate objects. Each extracted field is tagged with **provenance** (source file, field path, extraction method) and a **base confidence score** based on the source's structural reliability.
2. **Merge Layer (Deduplication & Conflict Resolution)**: Group records belonging to the same individual (primary key: email address, secondary key: normalized phone number, fallback: exact full name matching). Conflicting values are resolved using deterministic priority rules.
3. **Internal Canonical Record**: A rich, in-memory representation containing all available attributes, full provenance lists, and confidence metadata.
4. **Projection Layer**: Transforms the canonical record according to a runtime configuration JSON. It handles field selection, field renaming, missing-value policies (`null`, `omit`, `error`), and toggle options for provenance and confidence.
5. **Validation Layer**: Dynamically compiles a validation schema based on the runtime configuration and validates the projected output against it.

---

## 2. Canonical Schema Definition

The internal canonical schema is defined using Pydantic models to ensure runtime type-safety:

- **Candidate**:
  - `candidate_id`: `str` (UUIDv5 generated from primary email/name for determinism)
  - `full_name`: `str`
  - `emails`: `List[str]` (deduplicated, lowercased)
  - `phones`: `List[str]` (E.164 format)
  - `location`: `Location` `{city: str | null, region: str | null, country: str | null}` (ISO-3166 alpha-2)
  - `links`: `Links` `{linkedin: str | null, github: str | null, portfolio: str | null, other: List[str]}`
  - `headline`: `str | null`
  - `years_experience`: `float | null`
  - `skills`: `List[Skill]` `{name: str, confidence: float, sources: List[str]}`
  - `experience`: `List[Experience]` `{company: str, title: str, start: str | null, end: str | null, summary: str | null}` (Dates: `YYYY-MM`)
  - `education`: `List[Education]` `{institution: str, degree: str | null, field: str | null, end_year: int | null}`
  - `provenance`: `List[Provenance]` `{field: str, source: str, method: str}`
  - `github_analysis`: `GitHubAnalysis | null` (profile info, top repositories, primary language breakdown, complexity scores, and topics)
  - `overall_confidence`: `float` (0.0 to 1.0)

---

## 3. Normalization Rules

To ensure data consistency, the following normalization functions are applied during parsing/ingestion:

- **Phone Numbers**:
  - Strip all non-numeric characters (except leading `+`).
  - If a number has 10 digits and no leading `+`, prefix with `+1` (US default).
  - If it starts with `00`, replace with `+`.
  - Validate that it matches E.164 format: `^\+[1-9]\d{1,14}$`. If invalid, flag a warning and store as-is but with lower confidence.
- **Dates**:
  - Support inputs like `"January 2021"`, `"01/2021"`, `"2021-01-15"`, `"Jan 21"`, `"Present"`, `"Current"`.
  - Parse into `"YYYY-MM"` format. If `"Present"` or `"Current"`, normalize to `null` (representing ongoing) and record the state.
  - Calculate `years_experience` dynamically by summing the durations of non-overlapping experience items.
- **Skills**:
  - Lowercase, strip punctuation, and match against a canonical mapping dictionary (e.g. `{"python3": "Python", "py": "Python", "react.js": "React", "javascript": "JavaScript"}`).
  - If no match is found, capitalize each word and treat as a new canonical skill candidate with lower confidence.
- **Locations**:
  - Resolve country strings to ISO-3166-1 alpha-2 codes using a static mapping (e.g., `"United States"`, `"USA"`, `"US"` $\rightarrow$ `"US"`).

---

## 4. Entity Resolution & Conflict Resolution Policy

### Entity Resolution (Deduplication):
Candidates are merged if they share:
1. Any matching email in their `emails` list.
2. A matching normalized phone number (if emails are absent).
3. Exactly matching `full_name` AND a matching social link (e.g., same LinkedIn URL).

### Conflict Resolution Rules:
- **Single-Value Fields (Name, Headline, Location)**:
  - Select the value from the source with the highest field-level confidence.
    - If confidence is tied, select the value from the higher-priority source: `ATS JSON` (highest, 3) > `Recruiter CSV` (2) > `GitHub Parser` (1.5) > `LinkedIn/Social Scrape` (1) > `Recruiter Notes` (lowest, 0).
- **List/Set-Based Fields (Emails, Phones, Links)**:
  - Union all unique values. Deduplicate and normalize.
- **Skill Merging**:
  - If a skill is found in multiple sources, combine their source lists.
  - Recalculate confidence using an independent probability model:
    $$C_{\text{merged}} = 1 - \prod_{i} (1 - C_i)$$
    This ensures that corroboration across independent sources increases our confidence.
- **Experience & Education**:
  - Deduplicate entries. If two experience items share the same company and a highly similar title, merge them, retaining the earliest start date and latest end date.

---

## 5. Confidence Scoring Model

Every field starts with a base confidence score determined by the source and method:
- **Structured Fields (CSV/JSON directly mapped)**: 0.95
- **Structured Fields (Heuristically mapped/inferred)**: 0.80
- **Unstructured Fields (Regex extractor, e.g. emails, phones from text)**: 0.75
- **Unstructured Fields (Heuristic/NLP extractor, e.g. skills, experience from Notes)**: 0.60
- **GitHub Inferred/Extracted Fields (e.g. languages/topics as skills)**: 0.80 (profile details: 0.85, inferred experience: 0.50, analysis: 0.90)

### GitHub Repository Complexity Scoring Heuristics:
For candidates with GitHub URLs, each public non-fork repository is scored across 8 weighted signals:
1. **Repository Size (20% Weight)**: Measured on a logarithmic scale with a midpoint of 1000 KB.
2. **Estimated File Count (20% Weight)**: Inferred from size assuming an average file size of 5 KB.
3. **Language Diversity (15% Weight)**: Min-max normalization capped at 8 distinct programming languages.
4. **Stars Count (10% Weight)**: Logarithmic scale with a midpoint of 100 stars.
5. **Forks Count (10% Weight)**: Logarithmic scale with a midpoint of 50 forks.
6. **Topics Count (10% Weight)**: Number of metadata topics capped at 5.
7. **Community Signals (10% Weight)**: Wiki presence, Pages setup, and log-scaled open issues.
8. **Description Quality (5% Weight)**: Character length capped at 200 characters.

The final score ranges from 0.0 to 1.0 and maps to: `trivial` (<0.3), `simple` (0.3-0.5), `moderate` (0.5-0.7), `complex` (0.7-0.85), or `highly_complex` (0.85-1.0). An optional LLM prompt via `gpt-4o-mini` is triggered for non-trivial repositories (score >= 0.4) if `OPENAI_API_KEY` is provided to generate a qualitative complexity summary.

### Overall Profile Confidence:
The `overall_confidence` is a weighted average of the confidence of core fields:
$$\text{Overall Confidence} = 0.3 \cdot C_{\text{name}} + 0.3 \cdot C_{\text{emails}} + 0.2 \cdot C_{\text{experience}} + 0.2 \cdot C_{\text{skills}}$$
If a core field is missing, its individual confidence is treated as 0.0, penalizing incomplete profiles.

---

## 6. Runtime Projection Configuration & Validation

The Projection Layer transforms the internal canonical record into a tailored format using a JSON configuration file.

### Sample Configuration JSON:
```json
{
  "fields": {
    "full_name": "name",
    "emails": "contact_emails",
    "phones": "phones",
    "skills": "technical_skills",
    "experience": "work_history"
  },
  "include_provenance": false,
  "include_confidence": true,
  "missing_value_handling": "omit"
}
```

### Missing Value Policies:
- `null`: Outputs the key with a value of `null` (or `[]` for arrays).
- `omit`: Completely excludes the key from the output.
- `error`: Halts projection and logs a validation error indicating that a required field is missing.

### Validation Strategy:
We dynamically compile a JSON Schema based on the projection configuration (e.g. including renamed fields and asserting types) and run it through a standard validator (like Python's `jsonschema`) before writing the output, ensuring guaranteed correctness.

---

## 7. Edge Cases & Mitigation

1. **Circular Source Conflict**: Source A says candidate works at Company X (Confidence 0.9). Source B says candidate works at Company Y (Confidence 0.9).
   - *Mitigation*: Fall back to the most recently updated source file or list both in the experience history if dates don't overlap.
2. **Malformed/Incomplete Dates**: Resume lists experience as `"2020 - 2022"` (missing months).
   - *Mitigation*: Normalize to `"2020-01"` and `"2022-12"` respectively, and lower the experience item's confidence to 0.6 due to approximation.
3. **Common Name Overlap without Emails**: Ingesting two different candidates named "John Smith" with no emails.
   - *Mitigation*: Do not merge them. Create two separate profiles unless they share a verified unique identifier (like a phone number or LinkedIn handle).
4. **Duplicate Skills with Variations**: Ingesting `"React"`, `"React.js"`, and `"ReactJS"`.
   - *Mitigation*: Skill canonicalization dictionary maps all variations to `"React"`, and merges their sources/confidence scores.

---

## 8. Out of Scope (Time Constraints)
- **Deep Semantic NLP**: Using Large Language Models (LLMs) to parse natural language resumes (replaced with fast, deterministic regex and dictionary-based heuristics).
- **OCR/PDF Parsing**: Directly reading scanned image PDF resumes (assumed text is pre-extracted or using clean text/markdown/txt files for resume inputs).
- **Other Live Social Scrapers**: Making live network requests to LinkedIn or other social sites (public GitHub profile scraping is fully implemented, but other platforms remain out of scope).
