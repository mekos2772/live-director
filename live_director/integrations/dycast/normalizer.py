from __future__ import annotations

from live_director.domain.events import LiveEvent

from .models import DycastMessage


class DycastNormalizer:
    METHOD_MAP = {
        "WebcastChatMessage": "comment",
        "WebcastGiftMessage": "gift",
        "WebcastLikeMessage": "like",
        "WebcastMemberMessage": "member_join",
        "WebcastSocialMessage": "follow",
    }

    def normalize(self, message: DycastMessage) -> LiveEvent | None:
        method = message.method or ""
        event_type = self.METHOD_MAP.get(method)
        if event_type is None:
            return None

        user = message.user
        gift = message.gift
        room = message.room

        gift_count = 0
        if gift and gift.count is not None:
            try:
                gift_count = int(gift.count)
            except (TypeError, ValueError):
                gift_count = 0

        return LiveEvent(
            event_type=event_type,
            platform="douyin",
            user_id=user.id if user else "",
            nickname=user.name if user else "",
            content=message.content or "",
            room_id="",
            gift_name=gift.name if gift else "",
            gift_count=gift_count,
            metadata={
                "dycast_method": method,
                "dycast_message_id": message.id,
                "room": room.model_dump() if room else {},
                "gift": gift.model_dump() if gift else {},
                "user": user.model_dump() if user else {},
            },
        )
