from pydantic import BaseModel


class Settings(BaseModel):
    service_name: str = "forgetting-curve-v2"


settings = Settings()
