import argparse
import json
import os
import glob
import sys
from typing import List, Dict, Any

from candidate_transformer.parsers.csv_parser import CsvParser
from candidate_transformer.parsers.json_parser import JsonParser
from candidate_transformer.parsers.text_parser import TextParser
from candidate_transformer.parsers.github_parser import GitHubParser
from candidate_transformer.merger import CandidateMerger
from candidate_transformer.projection import ProjectionLayer
from candidate_transformer.validator import OutputValidator
from candidate_transformer.models import ProjectionConfig, Candidate

def run_pipeline(input_paths: List[str], config_dict: Dict[str, Any], github_urls: List[str] = None) -> List[Dict[str, Any]]:
    """
    Run the end-to-end transformer pipeline: Ingest -> Merge -> Project -> Validate.
    """
    # 1. Parse configuration
    config = ProjectionConfig(**config_dict)
    
    # 2. Ingest inputs
    raw_candidates = []
    
    for path in input_paths:
        # Support wildcard expansions
        files = glob.glob(path)
        if not files:
            print(f"Warning: No files matched pattern '{path}'", file=sys.stderr)
            continue
            
        for file in files:
            if not os.path.isfile(file):
                continue
                
            name = os.path.basename(file).lower()
            if name.endswith('.csv'):
                parser = CsvParser(source_name=file)
            elif name.endswith('.json'):
                parser = JsonParser(source_name=file)
            else:
                # Fallback to TextParser for txt/markdown/other unstructured notes
                parser = TextParser(source_name=file)
                
            try:
                parsed_records = parser.parse(file)
                raw_candidates.extend(parsed_records)
                print(f"Successfully parsed {len(parsed_records)} candidate(s) from '{file}'", file=sys.stderr)
            except Exception as e:
                print(f"Error parsing file '{file}': {str(e)}", file=sys.stderr)
                
    # 2b. Ingest GitHub profiles
    if github_urls:
        github_parser = GitHubParser(source_name="github")
        for url in github_urls:
            try:
                parsed_records = github_parser.parse(url)
                raw_candidates.extend(parsed_records)
                print(f"Successfully parsed {len(parsed_records)} candidate(s) from GitHub: '{url}'", file=sys.stderr)
            except Exception as e:
                print(f"Error parsing GitHub profile '{url}': {str(e)}", file=sys.stderr)

    if not raw_candidates:
        print("Error: No candidate records were parsed.", file=sys.stderr)
        return []

    # 3. Merge candidates (Entity Resolution & Conflict Resolution)
    print(f"Merging {len(raw_candidates)} parsed records...", file=sys.stderr)
    merger = CandidateMerger()
    canonical_candidates = merger.merge_candidates(raw_candidates)
    print(f"Identified {len(canonical_candidates)} unique canonical candidate(s).", file=sys.stderr)

    # 4. Project and Validate
    projector = ProjectionLayer()
    validator = OutputValidator(config)
    
    projected_outputs = []
    validation_failures = 0
    
    for idx, candidate in enumerate(canonical_candidates):
        try:
            # Projection
            projected = projector.project(candidate, config)
            
            # Validation
            is_valid, errors = validator.validate(projected)
            if not is_valid:
                validation_failures += 1
                print(f"Warning: Validation failed for projected candidate '{candidate.full_name or idx}':", file=sys.stderr)
                for err in errors:
                    print(f"  - {err}", file=sys.stderr)
                    
            projected_outputs.append(projected)
        except Exception as e:
            print(f"Error projecting candidate '{candidate.full_name or idx}': {str(e)}", file=sys.stderr)
            
    if validation_failures > 0:
        print(f"Pipeline finished with {validation_failures} validation failure(s) out of {len(projected_outputs)} profile(s).", file=sys.stderr)
    else:
        print(f"Pipeline finished successfully! All {len(projected_outputs)} profile(s) validated against schema.", file=sys.stderr)
        
    return projected_outputs

def main():
    parser = argparse.ArgumentParser(
        description="Multi-Source Candidate Data Transformer CLI - Ingests candidates from CSV, JSON, and TXT, merges profiles, and projects them according to dynamic configuration."
    )
    
    parser.add_argument(
        "--inputs", "-i",
        nargs="+",
        default=[],
        help="Input files or wildcard patterns (e.g. sample_inputs/*.csv sample_inputs/*.json)"
    )
    
    parser.add_argument(
        "--config", "-c",
        required=True,
        help="Path to the projection configuration JSON file."
    )
    
    parser.add_argument(
        "--output", "-o",
        help="Path to write the projected candidates JSON. If omitted, writes to standard output."
    )
    
    parser.add_argument(
        "--github", "-g",
        nargs="+",
        default=[],
        help="GitHub profile URLs or usernames to scrape (e.g. https://github.com/octocat or octocat)"
    )
    
    args = parser.parse_args()
    
    # Load configuration
    try:
        with open(args.config, 'r', encoding='utf-8') as f:
            config_dict = json.load(f)
    except Exception as e:
        print(f"Error loading configuration file '{args.config}': {str(e)}", file=sys.stderr)
        sys.exit(1)
        
    # Validate that at least one input source is provided
    if not args.inputs and not args.github:
        print("Error: At least one input source must be provided (--inputs or --github).", file=sys.stderr)
        sys.exit(1)
    
    # Run pipeline
    results = run_pipeline(args.inputs or [], config_dict, github_urls=args.github)
    
    # Save output or print
    output_str = json.dumps(results, indent=2, ensure_ascii=False)
    if args.output:
        try:
            with open(args.output, 'w', encoding='utf-8') as f:
                f.write(output_str)
            print(f"Saved {len(results)} profile(s) to '{args.output}'", file=sys.stderr)
        except Exception as e:
            print(f"Error saving output to '{args.output}': {str(e)}", file=sys.stderr)
            sys.exit(1)
    else:
        print(output_str)

if __name__ == "__main__":
    main()
