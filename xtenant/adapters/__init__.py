"""Subject adapters: the only subject-specific code in the instrument."""

from xtenant.adapters.crm_a import CrmAAdapter
from xtenant.adapters.base import Adapter
from xtenant.adapters.djangocrm import DjangoCrmAdapter
from xtenant.adapters.windmill import WindmillAdapter

__all__ = ["Adapter", "CrmAAdapter", "DjangoCrmAdapter", "WindmillAdapter"]
