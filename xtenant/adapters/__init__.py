"""Subject adapters: the only subject-specific code in the instrument."""

from xtenant.adapters.crm_a import CrmAAdapter
from xtenant.adapters.base import Adapter
from xtenant.adapters.windmill import WindmillAdapter

__all__ = ["Adapter", "CrmAAdapter", "WindmillAdapter"]
