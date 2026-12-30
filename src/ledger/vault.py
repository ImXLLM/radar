from src.modules.paper_execution.virtual_ledger import VirtualMarginLedger
from src.modules.paper_execution.position_tracker import PositionTracker, VirtualPosition
from src.modules.paper_execution.execution_gateway import ExecutionGateway
from src.ledger.precise_math import PreciseMath, MICRO_SCALE
from src.ledger.atomic_fence import ConsumedSignalAtomicFence


class SlippageToleranceBreachedError(Exception):
    """Raised when execution price slips beyond Spec-9B 15 bps boundary."""
    pass


class HardDrawdownFloorBreachedError(Exception):
    """Raised when account equity falls <= $70.00 floor."""
    pass


__all__ = [
    "VirtualMarginLedger",
    "PositionTracker",
    "VirtualPosition",
    "ExecutionGateway",
    "PreciseMath",
    "MICRO_SCALE",
    "ConsumedSignalAtomicFence",
    "SlippageToleranceBreachedError",
    "HardDrawdownFloorBreachedError",
]
