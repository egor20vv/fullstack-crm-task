"""Modules attached to this process."""

from collections.abc import Sequence

from kernel.application.module import IModule
from modules.crm import create_module as create_crm_module
from modules.runs import create_module as create_runs_module


def default_modules() -> Sequence[IModule]:
    """Modules the root loads. Add the next aggregate here."""
    return (create_crm_module(), create_runs_module())
