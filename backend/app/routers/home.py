from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app import services
from app.auth import current_user
from app.db import get_session
from app.models import User
from app.routers.common import found
from app.schemas import (
    ClearBoughtOut,
    MealOut,
    MealSet,
    RecipeCreate,
    RecipeOut,
    RecipeSave,
    ShoppingItemCreate,
    ShoppingItemOut,
    ShoppingItemUpdate,
)

router = APIRouter()


# ---------- Casa: lista de compras ----------


@router.get("/shopping", response_model=list[ShoppingItemOut])
def list_shopping(
    space_id: int,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    return services.list_shopping(session, user.id, space_id)


@router.post("/shopping", response_model=ShoppingItemOut, status_code=201)
def add_shopping_item(
    body: ShoppingItemCreate,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    return services.add_shopping_item(
        session, user.id, body.space_id, body.name, body.quantity
    )


# Antes de /shopping/{item_id}: senão "clear-bought" era lido como um id.
@router.post("/shopping/clear-bought", response_model=ClearBoughtOut)
def clear_bought(
    space_id: int,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    return {"deleted": services.clear_bought(session, user.id, space_id)}


@router.patch("/shopping/{item_id}", response_model=ShoppingItemOut)
def update_shopping_item(
    item_id: int,
    body: ShoppingItemUpdate,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    item = services.update_shopping_item(
        session, user.id, item_id, **body.model_dump(exclude_unset=True)
    )
    return found(item, "Item not found")


@router.delete("/shopping/{item_id}", status_code=204)
def delete_shopping_item(
    item_id: int,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    found(services.delete_shopping_item(session, user.id, item_id), "Item not found")


# ---------- Casa: receitas ----------


@router.get("/recipes", response_model=list[RecipeOut])
def list_recipes(
    space_id: int,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    return services.list_recipes(session, user.id, space_id)


@router.post("/recipes", response_model=RecipeOut, status_code=201)
def create_recipe(
    body: RecipeCreate,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    return services.create_recipe(
        session,
        user.id,
        body.space_id,
        body.name,
        [(i.name, i.quantity) for i in body.ingredients],
        body.instructions,
    )


@router.put("/recipes/{recipe_id}", response_model=RecipeOut)
def update_recipe(
    recipe_id: int,
    body: RecipeSave,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    recipe = services.update_recipe(
        session,
        user.id,
        recipe_id,
        body.name,
        [(i.name, i.quantity) for i in body.ingredients],
        body.instructions,
    )
    return found(recipe, "Recipe not found")


@router.delete("/recipes/{recipe_id}", status_code=204)
def delete_recipe(
    recipe_id: int,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    found(services.delete_recipe(session, user.id, recipe_id), "Recipe not found")


# ---------- Casa: ementa ----------


@router.get("/meal-plan", response_model=list[MealOut])
def list_meal_plan(
    space_id: int,
    start: date,
    end: date,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    return services.list_meal_plan(session, user.id, space_id, start, end)


@router.get("/meal-plan/missing", response_model=list[str])
def missing_for_menu(
    space_id: int,
    start: date,
    end: date,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    """O alerta: produtos por comprar que fazem falta às receitas da ementa."""
    return services.missing_for_menu(session, user.id, space_id, start, end)


@router.put("/meal-plan", response_model=MealOut)
def set_meal(
    body: MealSet,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    return services.set_meal(session, user.id, **body.model_dump())


@router.delete("/meal-plan/{entry_id}", status_code=204)
def delete_meal(
    entry_id: int,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    found(services.delete_meal(session, user.id, entry_id), "Meal not found")
