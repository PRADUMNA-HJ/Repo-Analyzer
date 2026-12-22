"""Domain models and enums for extracted software architecture graphs."""
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class NodeType(str, Enum):
    PROJECT = "PROJECT"
    DIRECTORY = "DIRECTORY"
    FILE = "FILE"
    MODULE = "MODULE"
    CLASS = "CLASS"
    FUNCTION = "FUNCTION"
    API_ROUTE = "API_ROUTE"
    DATABASE_MODEL = "DATABASE_MODEL"
    EXTERNAL_PACKAGE = "EXTERNAL_PACKAGE"


class EdgeType(str, Enum):
    CONTAINS = "CONTAINS"
    IMPORTS = "IMPORTS"
    CALLS = "CALLS"
    INHERITS = "INHERITS"
    DEFINES = "DEFINES"
    USES = "USES"
    EXPOSES_ROUTE = "EXPOSES_ROUTE"
    MAPS_TO_MODEL = "MAPS_TO_MODEL"


class RelationshipOrigin(str, Enum):
    TREE_STRUCTURE = "TREE_STRUCTURE"
    STATIC_AST = "STATIC_AST"
    STATIC_IMPORT = "STATIC_IMPORT"
    FRAMEWORK_PATTERN = "FRAMEWORK_PATTERN"
    REGEX_HEURISTIC = "REGEX_HEURISTIC"
    INFERRED = "INFERRED"


@dataclass
class ArchNode:
    id: str
    type: NodeType
    label: str
    file_path: Optional[str] = None
    language: Optional[str] = None
    start_line: Optional[int] = None
    end_line: Optional[int] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "type": self.type.value if isinstance(self.type, NodeType) else str(self.type),
            "label": self.label,
            "file_path": self.file_path,
            "language": self.language,
            "start_line": self.start_line,
            "end_line": self.end_line,
            "metadata": self.metadata,
        }


@dataclass
class ArchEdge:
    source: str
    target: str
    type: EdgeType
    confidence: str = "HIGH"
    relationship_origin: RelationshipOrigin = RelationshipOrigin.STATIC_IMPORT
    metadata: Dict[str, Any] = field(default_factory=dict)

    def key(self) -> str:
        t = self.type.value if isinstance(self.type, EdgeType) else str(self.type)
        return f"{self.source}|{t}|{self.target}"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.key(),
            "source": self.source,
            "target": self.target,
            "type": self.type.value if isinstance(self.type, EdgeType) else str(self.type),
            "confidence": self.confidence,
            "relationship_origin": (
                self.relationship_origin.value
                if isinstance(self.relationship_origin, RelationshipOrigin)
                else str(self.relationship_origin)
            ),
            "metadata": self.metadata,
        }


@dataclass
class ExtractedClass:
    name: str
    start_line: int
    end_line: Optional[int] = None
    methods: List[str] = field(default_factory=list)
    bases: List[str] = field(default_factory=list)
    is_model: bool = False
    fields: List[str] = field(default_factory=list)
    origin: RelationshipOrigin = RelationshipOrigin.STATIC_AST


@dataclass
class ExtractedFunction:
    name: str
    start_line: int
    end_line: Optional[int] = None
    params: List[str] = field(default_factory=list)
    calls: List[str] = field(default_factory=list)
    origin: RelationshipOrigin = RelationshipOrigin.STATIC_AST


@dataclass
class ExtractedImport:
    raw_module: str
    is_relative: bool = False
    level: int = 0
    origin: RelationshipOrigin = RelationshipOrigin.STATIC_IMPORT
    confidence: str = "HIGH"


@dataclass
class ExtractedRoute:
    method: str
    path: str
    handler: str
    start_line: int
    framework: str
    origin: RelationshipOrigin = RelationshipOrigin.FRAMEWORK_PATTERN
    confidence: str = "HIGH"


@dataclass
class ExtractedFileInfo:
    file_path: str
    language: str
    module_name: str
    classes: List[ExtractedClass] = field(default_factory=list)
    functions: List[ExtractedFunction] = field(default_factory=list)
    imports: List[ExtractedImport] = field(default_factory=list)
    routes: List[ExtractedRoute] = field(default_factory=list)
    parser_mode: str = "AST"
    parse_error: Optional[str] = None
