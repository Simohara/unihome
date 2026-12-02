from homeassistant.components._base import Entity, IntFlag, StrEnum


class HVACMode(StrEnum):
    OFF = "off"
    HEAT = "heat"
    COOL = "cool"
    HEAT_COOL = "heat_cool"
    AUTO = "auto"
    DRY = "dry"
    FAN_ONLY = "fan_only"


class ClimateEntityFeature(IntFlag):
    TARGET_TEMPERATURE = 1
    TARGET_TEMPERATURE_RANGE = 2
    TARGET_HUMIDITY = 4
    FAN_MODE = 8
    PRESET_MODE = 16
    SWING_MODE = 32
    TURN_OFF = 128
    TURN_ON = 256


class ClimateEntity(Entity):
    _attr_native_temperature_unit = None
    native_current_temperature = None
    native_target_temperature = None

    @property
    def native_temperature_unit(self):
        return getattr(self, "_attr_native_temperature_unit", getattr(self, "_attr_temperature_unit", None))

    @property
    def temperature_unit(self):
        return self.native_temperature_unit

    @property
    def current_temperature(self):
        return self.native_current_temperature

    @property
    def target_temperature(self):
        return self.native_target_temperature
