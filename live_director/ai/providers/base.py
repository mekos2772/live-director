from __future__ import annotations

from abc import ABC, abstractmethod

from live_director.domain.decisions import OutputDecision
from live_director.domain.events import LiveEvent


class AIProvider(ABC):
    @abstractmethod
    async def generate_decision(self, event: LiveEvent) -> OutputDecision:
        raise NotImplementedError
