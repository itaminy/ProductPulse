from typing import Annotated

from fastapi import Depends, Request

from backend.app.core.database import Database


def database(request: Request):
    return request.app.state.database


DatabaseDependency = Annotated[Database, Depends(database)]
