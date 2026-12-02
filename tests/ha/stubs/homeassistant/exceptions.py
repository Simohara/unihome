class HomeAssistantError(Exception):
    pass


class ConfigEntryNotReady(HomeAssistantError):
    pass


class Unauthorized(HomeAssistantError):
    def __init__(
        self,
        context=None,
        user_id: str | None = None,
        entity_id: str | None = None,
        config_entry_id: str | None = None,
        perm_category: str | None = None,
        permission: str | None = None,
    ) -> None:
        super().__init__(self.__class__.__name__)
        self.context = context
        if user_id is None and context is not None:
            user_id = context.user_id
        self.user_id = user_id
        self.entity_id = entity_id
        self.config_entry_id = config_entry_id
        self.perm_category = perm_category
        self.permission = permission
