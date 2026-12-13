"""Local, standard-library table and whole-report evidence verification."""
from .tables import Table
from .batch import audit
from .report import EvidenceVerifier

__version__ = '0.6.0'
__all__ = ['Table', 'audit', 'EvidenceVerifier', '__version__']
