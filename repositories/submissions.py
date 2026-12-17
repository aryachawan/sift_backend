from typing import Any
from uuid import UUID
from repositories.supabase import get_supabase_client
from schemas.common import Mode

class SubmissionRepository:
    table_name = "submissions"

    def find_by(self,column:str,value:str,mode:Mode | str) -> dict[str,Any] | None:
        mode_value = mode.value if isinstance(mode,Mode) else mode
        response = (get_supabase_client().table(self.table_name).select("*").eq(column,value).eq("mode",mode_value).limit(1).execute())
        return response.data[0] if response.data else None

    def create(self,payload: dict[str,Any]) -> dict[str,Any]:
        response = (get_supabase_client().table(self.table_name).insert(payload).execute())
        return response.data[0]

    def update(self,submission_id: UUID | str, payload: dict[str,Any]) -> dict[str,Any]:
        response = (
            get_supabase_client()
            .table(self.table_name)
            .update(payload)
            .eq("id",str(submission_id))
            .execute()
        )
        return response.data[0]

    def mark_failed(self,submission_id: UUID | str,*,error_code: str, error_message: str) -> None:
        self.update(
            submission_id,
            {
                "status":"failed",
                "error_code":error_code,
                "error_message":error_message
            },
        )