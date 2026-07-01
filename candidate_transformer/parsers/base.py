from abc import ABC, abstractmethod
from typing import List, Dict, Any

class BaseParser(ABC):
    def __init__(self, source_name: str):
        self.source_name = source_name

    @abstractmethod
    def parse(self, file_path: str) -> List[Dict[str, Any]]:
        """
        Parse the source file and return a list of raw candidate records.
        Each record should contain standard field values, provenance information, 
        and extraction confidence scores.
        """
        pass
