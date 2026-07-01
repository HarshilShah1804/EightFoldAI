from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional, Union

class Location(BaseModel):
    city: Optional[str] = None
    region: Optional[str] = None
    country: Optional[str] = None

class Links(BaseModel):
    linkedin: Optional[str] = None
    github: Optional[str] = None
    portfolio: Optional[str] = None
    other: List[str] = Field(default_factory=list)

class Skill(BaseModel):
    name: str
    confidence: float = 1.0
    sources: List[str] = Field(default_factory=list)

class Experience(BaseModel):
    company: str
    title: str
    start: Optional[str] = None  # YYYY-MM
    end: Optional[str] = None    # YYYY-MM or None (Present)
    summary: Optional[str] = None

class Education(BaseModel):
    institution: str
    degree: Optional[str] = None
    field: Optional[str] = None
    end_year: Optional[int] = None

class RepoComplexity(BaseModel):
    score: float = 0.0
    label: str = "trivial"  # trivial, simple, moderate, complex, highly_complex
    factors: Dict[str, Any] = Field(default_factory=dict)

class GitHubRepoAnalysis(BaseModel):
    name: str
    full_name: str = ""
    url: str = ""
    description: Optional[str] = None
    primary_language: Optional[str] = None
    languages: Dict[str, int] = Field(default_factory=dict)
    stars: int = 0
    forks: int = 0
    topics: List[str] = Field(default_factory=list)
    created_at: Optional[str] = None
    updated_at: Optional[str] = None
    complexity: RepoComplexity = Field(default_factory=RepoComplexity)
    llm_assessment: Optional[str] = None

class ComplexityDistribution(BaseModel):
    trivial: int = 0
    simple: int = 0
    moderate: int = 0
    complex: int = 0
    highly_complex: int = 0

class AggregateComplexity(BaseModel):
    average_score: float = 0.0
    max_score: float = 0.0
    total_repos_analyzed: int = 0
    complexity_distribution: ComplexityDistribution = Field(default_factory=ComplexityDistribution)

class LanguageBreakdown(BaseModel):
    language: str
    bytes: int = 0
    percentage: float = 0.0

class GitHubAnalysis(BaseModel):
    username: Optional[str] = None
    profile_url: Optional[str] = None
    public_repos_count: int = 0
    followers: int = 0
    following: int = 0
    account_created: Optional[str] = None
    primary_languages: List[LanguageBreakdown] = Field(default_factory=list)
    top_repositories: List[GitHubRepoAnalysis] = Field(default_factory=list)
    aggregate_complexity: AggregateComplexity = Field(default_factory=AggregateComplexity)
    total_stars: int = 0
    total_forks: int = 0
    unique_languages: int = 0
    unique_topics: List[str] = Field(default_factory=list)

class Provenance(BaseModel):
    field: str
    source: str
    method: str

class Candidate(BaseModel):
    candidate_id: str
    full_name: str
    emails: List[str] = Field(default_factory=list)
    phones: List[str] = Field(default_factory=list)
    location: Location = Field(default_factory=Location)
    links: Links = Field(default_factory=Links)
    headline: Optional[str] = None
    years_experience: Optional[float] = None
    skills: List[Skill] = Field(default_factory=list)
    experience: List[Experience] = Field(default_factory=list)
    education: List[Education] = Field(default_factory=list)
    provenance: List[Provenance] = Field(default_factory=list)
    github_analysis: Optional[GitHubAnalysis] = None
    overall_confidence: float = 0.0

class ProjectionConfig(BaseModel):
    fields: Dict[str, str]  # Map from original name (canonical field) to new name
    include_provenance: bool = True
    include_confidence: bool = True
    missing_value_handling: str = "null"  # "null", "omit", "error"
