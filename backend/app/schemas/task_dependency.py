from pydantic import BaseModel, ConfigDict, Field


class TaskDependencyCreate(BaseModel):
    depends_on_task_id: int = Field(strict=True, gt=0)


class TaskDependencyResponse(BaseModel):
    task_id: int
    depends_on_task_id: int

    model_config = ConfigDict(from_attributes=True)