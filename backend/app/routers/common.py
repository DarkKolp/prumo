from fastapi import HTTPException


def found(value, what="Not found"):
    """Os serviços devolvem None/False quando a coisa não existe: aqui isso vira 404."""
    if value is None or value is False:
        raise HTTPException(status_code=404, detail=what)
    return value
