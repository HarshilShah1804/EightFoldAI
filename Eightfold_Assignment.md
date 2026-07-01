
# Eightfold Engineering Intern (Jul–Dec 2026) – Assignment

# Multi-Source Candidate Data Transformer

## The Problem

Eightfold ingests candidate information from many places at once. Downstream products need one clean, canonical profile per candidate: a fixed set of fields, normalized formats, deduplicated across sources, and a record of where each value came from and how confident we are in it. Wrong-but-confident is worse than honestly-empty because a bad value silently pollutes hiring decisions.

Your job is to build the transformer that turns these messy inputs into one trustworthy profile.

---

# Inputs (Source Types)

You **must handle at least one structured source and one unstructured source**.

Sources may be missing, empty, malformed, or contain conflicting values.

## Structured Sources (pick at least one)

- **Recruiter CSV export**
  - name
  - email
  - phone
  - current_company
  - title
- **ATS JSON blob**
  - Semi-structured
  - Uses different field names from the canonical schema.

## Unstructured Sources (pick at least one)

- **GitHub profile URL**
  - name
  - bio
  - repositories
  - languages
- **LinkedIn profile URL**
  - name
  - headline
  - experience
  - education
- **Resume file(s)** (PDF/DOCX)
- **Recruiter notes (.txt)**

---

# Default Output Schema

| Field | Type | Notes |
|------|------|------|
| candidate_id | string | |
| full_name | string | |
| emails | string[] | |
| phones | string[] | E.164 format |
| location | {city, region, country} | Country: ISO-3166 alpha-2 |
| links | {linkedin, github, portfolio, other[]} | |
| headline | string \| null | |
| years_experience | number \| null | |
| skills | [{name, confidence, sources[]}] | Canonical skill names |
| experience | [{company, title, start, end, summary}] | Dates: YYYY-MM |
| education | [{institution, degree, field, end_year}] | |
| provenance | [{field, source, method}] | Where every value came from |
| overall_confidence | number | |

---

# Required Twist — Configurable Output

The pipeline must support runtime configuration without code changes.

Capabilities:

- Select a subset of fields.
- Rename/remap fields.
- Apply per-field normalization (e.g. E.164 phones, canonical skills).
- Toggle provenance.
- Toggle confidence.
- Configure missing-value handling:
  - `null`
  - `omit`
  - `error`

Maintain a clean separation between:

1. Internal canonical record
2. Projection layer

Validate the projected output against the requested schema.

---

# Input / Output Surface

Provide either:

- A small CLI (**preferred**)
- A minimal UI

Document how to run it in the README.

---

# Constraints

## Deterministic & Explainable

- Same inputs produce same outputs.
- Every field is traceable to its source and extraction method.

## Robust

- Missing or malformed inputs must not crash the pipeline.
- Unknown values become `null`.
- Never invent data.

## Scalable

- Should reasonably process thousands of candidates.

---

# Step 1 – Technical Design (One Page, No Code)

Include:

- Pipeline / architecture
- Canonical schema
- Normalization rules
- Merge/conflict resolution policy
- Confidence scoring
- Runtime projection configuration
- Validation strategy
- 3–5 edge cases
- Items intentionally left out under time constraints

**Deliverable**

`<YourFullName>_<YourEmail>_Eightfold.pdf`

---

# Step 2 – Implementation

Requirements:

- End-to-end working pipeline.
- Produce schema-valid JSON.
- Support at least:
  - One structured source.
  - One unstructured source.
- Normalize dates and phones.
- Canonicalize skills.
- Merge data across sources.
- Populate provenance and confidence.
- Validate output.
- Gracefully handle bad inputs.
- Provide CLI or minimal UI.

Optional:

- Tests or gold-profile comparisons.

**Deliverables**

- Public GitHub repository
- README
- Runnable code
- Output examples
- Tests (optional)
- ~2 minute demo video

---

# Submission

Submit:

1. One-page design PDF.
2. Public GitHub repository.
3. README.
4. Output on sample inputs.
5. Demo video.

---

# Evaluation Criteria

The reviewers look for:

- Correctness
- Sound architecture
- Clear reasoning
- Good conflict-resolution policy
- Honest edge-case handling
- Explainable implementation

They are **not** evaluating UI polish or typing speed.
