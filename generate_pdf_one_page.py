import os
from fpdf import FPDF

class OnePageDesignPDF(FPDF):
    def header(self):
        # Top banner background
        self.set_fill_color(26, 54, 93)  # Dark Navy Blue
        self.rect(0, 0, 210, 22, 'F')
        
        # Title
        self.set_y(4)
        self.set_font('helvetica', 'B', 12)
        self.set_text_color(255, 255, 255)
        self.cell(0, 5, 'Multi-Source Candidate Data Transformer - Technical Design', 0, 1, 'C')
        
        # Subtitle / Candidate Info
        self.set_font('helvetica', '', 8)
        self.cell(0, 4, 'Candidate: Harshil Shah | Email: harshil.s@iitgn.ac.in | Role: Engineering Intern (Jul-Dec 2026)', 0, 1, 'C')
        self.ln(5)

    def footer(self):
        self.set_y(-10)
        self.set_font('helvetica', 'I', 7)
        self.set_text_color(128, 128, 128)
        self.cell(0, 5, 'Eightfold Engineering Intern Assignment - Confidential', 0, 0, 'C')

def generate_pdf():
    pdf = OnePageDesignPDF()
    pdf.add_page()
    pdf.set_margins(10, 25, 10)
    pdf.set_auto_page_break(False)
    
    # Left Column coordinates
    col1_x = 10
    col_width = 92
    col2_x = 108
    
    # Let's write Left Column
    pdf.set_y(26)
    pdf.set_x(col1_x)
    
    # 1. Pipeline & Architecture
    pdf.set_font('helvetica', 'B', 8.5)
    pdf.set_text_color(43, 108, 176) # Blue
    pdf.cell(col_width, 4, '1. Pipeline & System Architecture', 0, 1, 'L')
    pdf.set_font('helvetica', '', 7)
    pdf.set_text_color(45, 55, 72) # Dark grey
    
    arch_text = (
        "A modular, deterministic, unidirectional pipeline built for correctness and explainability:\n"
        "- Ingestion/Parser Layer: Ingests CSV, JSON, TXT notes, and public GitHub profile URLs.\n"
        "- Entity Resolution/Merge Layer: Groups candidates by email, normalized phone, or exact name + social link.\n"
        "- Projection Layer: Transforms the canonical profile per runtime configuration JSON.\n"
        "- Validation Layer: Runs schema-validation on projected JSON outputs prior to export."
    )
    pdf.set_x(col1_x)
    pdf.multi_cell(col_width, 3.2, arch_text)
    pdf.ln(2)
    
    # 2. Canonical Schema Definition
    pdf.set_x(col1_x)
    pdf.set_font('helvetica', 'B', 8.5)
    pdf.set_text_color(43, 108, 176)
    pdf.cell(col_width, 4, '2. Canonical Schema Definition', 0, 1, 'L')
    pdf.set_font('helvetica', '', 7)
    pdf.set_text_color(45, 55, 72)
    
    schema_text = (
        "- candidate_id: string (stable UUIDv5 based on primary email/name)\n"
        "- full_name: string (longest/most complete representation)\n"
        "- emails: string[] (deduplicated, normalized, lowercased)\n"
        "- phones: string[] (normalized to E.164 format)\n"
        "- location: {city, region, country} (country normalized to ISO-3166 alpha-2)\n"
        "- links: {linkedin, github, portfolio, other[]}\n"
        "- headline: string | null\n"
        "- years_experience: float | null (inferred from job dates)\n"
        "- skills: [{name, confidence, sources[]}] (canonical skill names)\n"
        "- experience: [{company, title, start, end, summary}] (dates normalized to YYYY-MM)\n"
        "- education: [{institution, degree, field, end_year}]\n"
        "- provenance: [{field, source, method}] (origin metadata for each field)\n"
        "- github_analysis: {username, profile_url, public_repos_count, followers, following, primary_languages, top_repositories, aggregate_complexity, total_stars/forks}\n"
        "- overall_confidence: float [0.0 - 1.0]"
    )
    pdf.set_x(col1_x)
    pdf.multi_cell(col_width, 3.2, schema_text)
    pdf.ln(2)
    
    # 3. Normalization Rules
    pdf.set_x(col1_x)
    pdf.set_font('helvetica', 'B', 8.5)
    pdf.set_text_color(43, 108, 176)
    pdf.cell(col_width, 4, '3. Normalization Rules', 0, 1, 'L')
    pdf.set_font('helvetica', '', 7)
    pdf.set_text_color(45, 55, 72)
    
    norm_text = (
        "- Phone Numbers: Strip non-numbers; default country code (+1) if 10-digit; validate E.164.\n"
        "- Dates: Support multiple inputs ('Jan 21', '2021-01', 'Present'); convert to YYYY-MM; present -> null.\n"
        "- Skills: Strip punctuation; lookup canonical mapping (e.g., 'reactjs' -> 'React'); lowercase fallback.\n"
        "- Location: Standardize country to ISO-3166-1 alpha-2 (e.g., 'United States' -> 'US') via lookup table."
    )
    pdf.set_x(col1_x)
    pdf.multi_cell(col_width, 3.2, norm_text)
    pdf.ln(2)
 
    # 4. Out of Scope Under Time Constraints
    pdf.set_x(col1_x)
    pdf.set_font('helvetica', 'B', 8.5)
    pdf.set_text_color(43, 108, 176)
    pdf.cell(col_width, 4, '4. Out of Scope (Time Constraints)', 0, 1, 'L')
    pdf.set_font('helvetica', '', 7)
    pdf.set_text_color(45, 55, 72)
    
    scope_text = (
        "- LLM Ingestion: Using AI models for general unstructured resume text parsing.\n"
        "- Scanners/OCR: Ingestion of scanned PDF images without text layers.\n"
        "- Other Live APIs: Scraping other networks like LinkedIn (only GitHub public API is active)."
    )
    pdf.set_x(col1_x)
    pdf.multi_cell(col_width, 3.2, scope_text)
    
    # --- Now write Right Column ---
    pdf.set_y(26)
    
    # 5. Entity Resolution & Conflict Resolution Policy
    pdf.set_x(col2_x)
    pdf.set_font('helvetica', 'B', 8.5)
    pdf.set_text_color(43, 108, 176)
    pdf.cell(col_width, 4, '5. Entity Resolution & Conflict Resolution', 0, 1, 'L')
    pdf.set_font('helvetica', '', 7)
    pdf.set_text_color(45, 55, 72)
    
    conflict_text = (
        "- Deduplication: Match records sharing any verified email, normalized phone, or exact name + social link.\n"
        "- Single-Value Fields: Select value with highest confidence. Tie-breaker goes to source priority: ATS JSON > Recruiter CSV > GitHub > LinkedIn > Notes.\n"
        "- List Fields (Emails, Phones, Links): Merge and deduplicate.\n"
        "- Skills Merging: Combine sources. Boost confidence mathematically:\n"
        "  C_merged = 1 - product(1 - C_i) for independent source confirmations.\n"
        "- Experience: If company and job title are highly similar, merge into a single item covering the overall date span."
    )
    pdf.set_x(col2_x)
    pdf.multi_cell(col_width, 3.2, conflict_text)
    pdf.ln(2)
    
    # 6. Confidence Scoring Model
    pdf.set_x(col2_x)
    pdf.set_font('helvetica', 'B', 8.5)
    pdf.set_text_color(43, 108, 176)
    pdf.cell(col_width, 4, '6. Confidence Scoring & Complexity Model', 0, 1, 'L')
    pdf.set_font('helvetica', '', 7)
    pdf.set_text_color(45, 55, 72)
    
    conf_text = (
        "- Base Confidence: Direct structures (0.95), regex extracts (0.75), text heuristics (0.60).\n"
        "- GitHub Ingestion: Profile details (0.85), skill mapping (0.80), inferred jobs (0.50), analysis (0.90).\n"
        "- Repo Complexity: Scores non-fork repos (0.0 to 1.0) using 8 weighted factors (size, files, stars, forks, languages, topics, community, desc) mapping to 5 labels (trivial to highly_complex).\n"
        "- Overall Profile Confidence: Weighted average of core fields:\n"
        "  C_overall = 0.3*C_name + 0.3*C_emails + 0.2*C_experience + 0.2*C_skills\n"
        "  (Missing required fields are scored as 0.0, penalizing incomplete profiles)."
    )
    pdf.set_x(col2_x)
    pdf.multi_cell(col_width, 3.2, conf_text)
    pdf.ln(2)
    
    # 7. Runtime Projection Configuration & Validation
    pdf.set_x(col2_x)
    pdf.set_font('helvetica', 'B', 8.5)
    pdf.set_text_color(43, 108, 176)
    pdf.cell(col_width, 4, '7. Runtime Projection & Validation', 0, 1, 'L')
    pdf.set_font('helvetica', '', 7)
    pdf.set_text_color(45, 55, 72)
    
    proj_text = (
        "- Projection Capabilities: Support runtime filtering, renaming/mapping, toggling provenance/confidence.\n"
        "- Missing-Value Handling:\n"
        "  - 'null': Keep the key and write null/empty array.\n"
        "  - 'omit': Exclude the field completely from the output.\n"
        "  - 'error': Throw a validation exception.\n"
        "- Validation Strategy: Dynamically compile a JSON schema from the projection config and validate the output using standard libraries (e.g. jsonschema) before exporting."
    )
    pdf.set_x(col2_x)
    pdf.multi_cell(col_width, 3.2, proj_text)
    pdf.ln(2)
    
    # 8. Key Edge Cases & Mitigation
    pdf.set_x(col2_x)
    pdf.set_font('helvetica', 'B', 8.5)
    pdf.set_text_color(43, 108, 176)
    pdf.cell(col_width, 4, '8. Key Edge Cases & Mitigation', 0, 1, 'L')
    pdf.set_font('helvetica', '', 7)
    pdf.set_text_color(45, 55, 72)
    
    edge_text = (
        "- Partial/Incomplete Dates (e.g. '2021' only): Default start month to 01, end month to 12. Reduce experience item confidence to 0.6.\n"
        "- Circular Experience Overlaps: Prioritize most recent source or represent as separate historical roles if dates do not conflict.\n"
        "- Identical Names without Emails: Do not merge. Treat as separate candidate entities unless validated social links or phone numbers match."
    )
    pdf.set_x(col2_x)
    pdf.multi_cell(col_width, 3.2, edge_text)
    
    pdf.output('Harshil_Shah_harshil.s@iitgn.ac.in_Eightfold.pdf')
    print("One-page PDF successfully generated!")

if __name__ == '__main__':
    generate_pdf()
