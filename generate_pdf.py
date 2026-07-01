import os
from fpdf import FPDF

class DesignDocPDF(FPDF):
    def header(self):
        self.set_font('helvetica', 'B', 8)
        self.set_text_color(128, 128, 128)
        self.cell(90, 10, 'Technical Design: Multi-Source Candidate Data Transformer', 0, 0, 'L')
        self.cell(90, 10, 'Harshil Shah | harshil.s@iitgn.ac.in', 0, 0, 'R')
        self.ln(10)
        # Horizontal line
        self.set_draw_color(200, 200, 200)
        self.line(15, 20, 195, 20)
        self.ln(2)

    def footer(self):
        self.set_y(-15)
        self.set_font('helvetica', 'I', 8)
        self.set_text_color(128, 128, 128)
        self.cell(0, 10, f'Page {self.page_no()}/{{nb}}', 0, 0, 'C')

def clean_text(text):
    # Replace non-latin1 characters with ASCII equivalents
    replacements = {
        '\u2013': '-',
        '\u2014': '-',
        '\u2019': "'",
        '\u201c': '"',
        '\u201d': '"',
        '\u2192': '->',
        '\u22c5': '*',
        '\u220f': 'Product',
        '\u2211': 'Sum',
        '\\rightarrow': '->',
        '\\cdot': '*',
        '\\text': '',
        '\\prod': 'Product',
        '\\sum': 'Sum',
        '$$': '',
        '$': '',
        '{': '',
        '}': '',
        '^': '',
        '_': '',
    }
    for orig, rep in replacements.items():
        text = text.replace(orig, rep)
    return text

def create_pdf(input_md, output_pdf):
    pdf = DesignDocPDF()
    pdf.alias_nb_pages()
    pdf.add_page()
    pdf.set_margins(15, 25, 15)
    
    # Title
    pdf.set_font('helvetica', 'B', 18)
    pdf.set_text_color(26, 54, 93)  # Dark Blue
    pdf.cell(0, 10, 'Multi-Source Candidate Data Transformer', 0, 0, 'L')
    pdf.ln(10)
    
    pdf.set_font('helvetica', 'B', 12)
    pdf.set_text_color(74, 85, 104)  # Charcoal
    pdf.cell(0, 8, 'Technical Design Document', 0, 0, 'L')
    pdf.ln(8)
    
    # Candidate details box
    pdf.set_fill_color(240, 244, 248) # Light blue-grey background
    pdf.rect(15, 45, 180, 22, 'F')
    pdf.set_y(47)
    
    pdf.set_x(18)
    pdf.set_font('helvetica', 'B', 9)
    pdf.set_text_color(45, 55, 72)
    pdf.write(5, "Candidate: ")
    pdf.set_font('helvetica', '', 9)
    pdf.write(5, "Harshil Shah\n")
    
    pdf.set_x(18)
    pdf.set_font('helvetica', 'B', 9)
    pdf.write(5, "Email: ")
    pdf.set_font('helvetica', '', 9)
    pdf.write(5, "harshil.s@iitgn.ac.in\n")
    
    pdf.set_x(18)
    pdf.set_font('helvetica', 'B', 9)
    pdf.write(5, "Role: ")
    pdf.set_font('helvetica', '', 9)
    pdf.write(5, "Eightfold Engineering Intern (Jul-Dec 2026) Assignment\n")
    
    pdf.set_y(72)
    
    # Read Markdown file
    with open(input_md, 'r', encoding='utf-8') as f:
        lines = f.readlines()
        
    for line in lines:
        line = line.strip()
        if not line:
            pdf.ln(2)
            continue
            
        # Skip headers parsed in the box
        if line.startswith("# Technical Design") or line.startswith("**Candidate:") or line.startswith("**Email:") or line.startswith("**Role:"):
            continue
        if line.startswith("---"):
            pdf.ln(2)
            continue
            
        line = clean_text(line)
        
        # Parse Markdown headers
        if line.startswith("## "):
            pdf.ln(4)
            pdf.set_font('helvetica', 'B', 12)
            pdf.set_text_color(43, 108, 176) # Medium Blue
            pdf.cell(0, 8, line[3:], 0, 0, 'L')
            pdf.ln(8)
        elif line.startswith("### "):
            pdf.ln(2)
            pdf.set_font('helvetica', 'B', 10)
            pdf.set_text_color(45, 55, 72)
            pdf.cell(0, 6, line[4:], 0, 0, 'L')
            pdf.ln(6)
        elif line.startswith("- ") or line.startswith("* "):
            pdf.set_font('helvetica', '', 9.5)
            pdf.set_text_color(45, 55, 72)
            pdf.set_x(20)
            pdf.write(5, "- ")
            text = line[2:]
            
            parts = text.split("**")
            for i, part in enumerate(parts):
                if i % 2 == 1:
                    pdf.set_font('helvetica', 'B', 9.5)
                else:
                    pdf.set_font('helvetica', '', 9.5)
                pdf.write(5, part)
            pdf.ln(5)
        elif line.startswith("1. ") or line.startswith("2. ") or line.startswith("3. ") or line.startswith("4. ") or line.startswith("5. "):
            pdf.set_font('helvetica', '', 9.5)
            pdf.set_text_color(45, 55, 72)
            pdf.set_x(20)
            
            parts = line.split("**")
            for i, part in enumerate(parts):
                if i % 2 == 1:
                    pdf.set_font('helvetica', 'B', 9.5)
                else:
                    pdf.set_font('helvetica', '', 9.5)
                pdf.write(5, part)
            pdf.ln(5)
        elif line.startswith("$$") or line.startswith("```") or line.startswith("graph ") or line.startswith("A[") or line.startswith("B[") or line.startswith("C[") or line.startswith("D[") or line.startswith("E[") or line.startswith("F[") or line.startswith("G[") or line.startswith("B -->") or line.startswith("C -->") or line.startswith("D -->") or line.startswith("E -->") or line.startswith("F -->"):
            # Render code/diagrams as courier block
            pdf.set_font('courier', '', 8.5)
            pdf.set_text_color(113, 128, 150)
            pdf.set_x(20)
            clean_line = line.replace("```mermaid", "").replace("```", "")
            if clean_line:
                pdf.cell(0, 4, clean_line, 0, 0, 'L')
                pdf.ln(4)
        else:
            # Paragraph
            pdf.set_font('helvetica', '', 9.5)
            pdf.set_text_color(45, 55, 72)
            pdf.set_x(15)
            
            # Simple bold parser for markdown inline bold
            parts = line.split("**")
            for i, part in enumerate(parts):
                if i % 2 == 1:
                    pdf.set_font('helvetica', 'B', 9.5)
                else:
                    pdf.set_font('helvetica', '', 9.5)
                pdf.write(5, part)
            pdf.ln(5)

    # Save PDF
    pdf.output(output_pdf)
    print(f"PDF generated: {output_pdf}")

if __name__ == '__main__':
    create_pdf('design_doc.md', 'Harshil_Shah_harshil.s@iitgn.ac.in_Eightfold.pdf')
