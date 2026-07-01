import re
import datetime
from typing import List, Tuple, Dict, Optional

# Canonical skill mapping dictionary
CANONICAL_SKILLS = {
    "python": "Python",
    "python3": "Python",
    "python2": "Python",
    "py": "Python",
    "js": "JavaScript",
    "javascript": "JavaScript",
    "es6": "JavaScript",
    "ts": "TypeScript",
    "typescript": "TypeScript",
    "react": "React",
    "reactjs": "React",
    "react.js": "React",
    "node": "Node.js",
    "nodejs": "Node.js",
    "node.js": "Node.js",
    "vue": "Vue.js",
    "vuejs": "Vue.js",
    "angular": "Angular",
    "angularjs": "Angular",
    "html": "HTML",
    "html5": "HTML",
    "css": "CSS",
    "css3": "CSS",
    "docker": "Docker",
    "kubernetes": "Kubernetes",
    "k8s": "Kubernetes",
    "aws": "AWS",
    "amazon web services": "AWS",
    "gcp": "GCP",
    "google cloud": "GCP",
    "google cloud platform": "GCP",
    "azure": "Azure",
    "microsoft azure": "Azure",
    "ml": "Machine Learning",
    "machine learning": "Machine Learning",
    "ai": "Artificial Intelligence",
    "nlp": "Natural Language Processing",
    "git": "Git",
    "github": "Git",
    "sql": "SQL",
    "postgresql": "PostgreSQL",
    "postgres": "PostgreSQL",
    "mysql": "MySQL",
    "mongodb": "MongoDB",
    "mongo": "MongoDB",
    "c++": "C++",
    "cpp": "C++",
    "java": "Java",
    "golang": "Go",
    "go": "Go",
    "rust": "Rust",
    "spark": "Apache Spark",
    "hadoop": "Apache Hadoop",
}

# ISO-3166-1 alpha-2 country mapping dictionary
COUNTRY_MAPPING = {
    "united states": "US",
    "united states of america": "US",
    "usa": "US",
    "us": "US",
    "united kingdom": "GB",
    "uk": "GB",
    "great britain": "GB",
    "gb": "GB",
    "india": "IN",
    "canada": "CA",
    "germany": "DE",
    "deutschland": "DE",
    "france": "FR",
    "japan": "JP",
    "australia": "AU",
    "china": "CN",
    "singapore": "SG",
    "netherlands": "NL",
    "brazil": "BR",
}

def normalize_phone(phone: str) -> str:
    """Normalize a phone number to E.164 format."""
    if not phone:
        return ""
    # Remove all characters except digits and '+'
    cleaned = re.sub(r'[^\d+]', '', phone)
    
    # If starting with 00, replace with +
    if cleaned.startswith("00"):
        cleaned = "+" + cleaned[2:]
        
    # Standardize US 10-digit numbers
    if len(cleaned) == 10 and not cleaned.startswith("+"):
        cleaned = "+1" + cleaned
    elif len(cleaned) == 11 and cleaned.startswith("1"):
        cleaned = "+" + cleaned
    elif not cleaned.startswith("+") and cleaned:
        cleaned = "+" + cleaned
        
    # Validate E.164 format
    if re.match(r'^\+[1-9]\d{1,14}$', cleaned):
        return cleaned
    return phone  # Return raw if unable to conform to E.164

def parse_date(date_str: str) -> Optional[str]:
    """Parse various date formats and normalize to YYYY-MM."""
    if not date_str:
        return None
        
    clean_date = date_str.strip().lower()
    if clean_date in ["present", "current", "ongoing", "now", "active"]:
        return None  # ongoing
        
    # Check for YYYY-MM
    match = re.match(r'^(\d{4})-(\d{2})$', date_str)
    if match:
        return date_str
        
    # Check for YYYY
    match = re.match(r'^(\d{4})$', date_str)
    if match:
        return f"{date_str}-01"
        
    # Check for MM/YYYY or MM-YYYY
    match = re.match(r'^(\d{1,2})[/-](\d{4})$', date_str)
    if match:
        month = int(match.group(1))
        year = int(match.group(2))
        return f"{year:04d}-{month:02d}"

    # Parse names like "Jan 2021", "January 2021", "Jan 21"
    months_map = {
        "jan": 1, "january": 1,
        "feb": 2, "february": 2,
        "mar": 3, "march": 3,
        "apr": 4, "april": 4,
        "may": 5,
        "jun": 6, "june": 6,
        "jul": 7, "july": 7,
        "aug": 8, "august": 8,
        "sep": 9, "september": 9, "sept": 9,
        "oct": 10, "october": 10,
        "nov": 11, "november": 11,
        "dec": 12, "december": 12
    }
    
    # Try Month YYYY
    parts = re.split(r'[\s,]+', clean_date)
    if len(parts) >= 2:
        month_part = parts[0]
        year_part = parts[1]
        
        # Check if year is first (YYYY Month)
        if parts[0].isdigit() and len(parts[0]) == 4:
            year_part = parts[0]
            month_part = parts[1]
            
        month = None
        for k, v in months_map.items():
            if month_part.startswith(k):
                month = v
                break
                
        if month:
            # Handle 2-digit years
            if year_part.isdigit():
                year = int(year_part)
                if len(year_part) == 2:
                    year += 2000 if year < 50 else 1900
                return f"{year:04d}-{month:02d}"
                
    return date_str  # Return original if parsing fails

def canonicalize_skill(skill_name: str) -> str:
    """Normalize a skill name to its canonical form."""
    if not skill_name:
        return ""
    clean_name = re.sub(r'[^\w\s#+.-]', '', skill_name).strip().lower()
    return CANONICAL_SKILLS.get(clean_name, skill_name.strip().title())

def normalize_country(country_str: str) -> Optional[str]:
    """Standardize a country string to ISO-3166-1 alpha-2."""
    if not country_str:
        return None
    clean_country = country_str.strip().lower()
    return COUNTRY_MAPPING.get(clean_country, country_str.strip().upper())

def calculate_years_experience(experience_list: list) -> float:
    """
    Calculate total years of experience, merging overlapping intervals.
    Each item in experience_list must have 'start' and 'end' dates in YYYY-MM.
    If 'end' is None, uses today's date.
    """
    intervals = []
    current_date = datetime.datetime.now()
    current_year = current_date.year
    current_month = current_date.month

    for exp in experience_list:
        start_str = exp.start if hasattr(exp, "start") else exp.get("start")
        end_str = exp.end if hasattr(exp, "end") else exp.get("end")
        
        if not start_str:
            continue
            
        # Parse start
        try:
            sy, sm = map(int, start_str.split("-"))
            start_val = sy * 12 + sm
        except ValueError:
            continue
            
        # Parse end
        if not end_str:
            # Ongoing
            end_val = current_year * 12 + current_month
        else:
            try:
                ey, em = map(int, end_str.split("-"))
                end_val = ey * 12 + em
            except ValueError:
                # If invalid end, assume same month as start (duration 0) or ignore
                end_val = start_val

        if start_val <= end_val:
            intervals.append((start_val, end_val))

    if not intervals:
        return 0.0

    # Sort intervals by start value
    intervals.sort(key=lambda x: x[0])
    
    # Merge overlapping intervals
    merged = []
    curr_start, curr_end = intervals[0]
    
    for start, end in intervals[1:]:
        if start <= curr_end:
            # Overlapping, expand end if necessary
            curr_end = max(curr_end, end)
        else:
            # Non-overlapping, save current and start new
            merged.append((curr_start, curr_end))
            curr_start, curr_end = start, end
    merged.append((curr_start, curr_end))

    # Calculate total duration in months
    total_months = sum((end - start) for start, end in merged)
    return round(total_months / 12.0, 1)
