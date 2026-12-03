"""Negative-control switches for a measurement (DESIGN 6.9). Never a service option: nothing in
jurisengine.service imports this module, and each switch is undone when its block ends."""
from contextlib import contextmanager

from ..service import pipeline
from ..service.memory_ports import MemoryPorts
from .ablation import FilterOffPorts


def filter_off(ports: MemoryPorts) -> MemoryPorts:
    """The 6.2 adapter: retrieval over every loaded jurisdiction; pins and lookup unchanged."""
    return FilterOffPorts.wrap(ports)


@contextmanager
def validator_off():
    """D3's citation check and the grounding check report no problem inside the block."""
    saved = (pipeline.validate_citations, pipeline._ungrounded)
    pipeline.validate_citations = lambda *args, **kwargs: []
    pipeline._ungrounded = lambda *args, **kwargs: []
    try:
        yield
    finally:
        pipeline.validate_citations, pipeline._ungrounded = saved
