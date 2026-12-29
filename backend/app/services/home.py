from sqlalchemy import delete, func, select
from sqlalchemy.orm import selectinload

from app.models import MealPlanEntry, Recipe, RecipeIngredient, ShoppingItem
from app.services.common import UNSET, _check_range, _clean, _in_space, require_member

MEALS = ("lunch", "dinner")


# ---------- Casa: lista de compras ----------


def list_shopping(session, user_id, space_id):
    """Por comprar primeiro, comprados no fim; dentro de cada grupo, pela ordem em que entraram."""
    require_member(session, user_id, space_id)
    query = (
        select(ShoppingItem)
        .where(ShoppingItem.space_id == space_id)
        .order_by(ShoppingItem.bought, ShoppingItem.id)
    )
    return session.scalars(query).all()


def add_shopping_item(session, user_id, space_id, name, quantity=None):
    """Junta um produto. Se já está na lista por comprar (mesmo nome, sem contar
    maiúsculas), não o repete: devolve o que já lá está."""
    require_member(session, user_id, space_id)
    name = name.strip()
    existing = session.scalar(
        select(ShoppingItem).where(
            ShoppingItem.space_id == space_id,
            ShoppingItem.bought.is_(False),
            func.lower(ShoppingItem.name) == name.lower(),
        )
    )
    if existing is not None:
        return existing
    item = ShoppingItem(space_id=space_id, name=name, quantity=_clean(quantity))
    session.add(item)
    session.commit()
    return item


def update_shopping_item(
    session, user_id, item_id, *, name=None, quantity=UNSET, bought=None
):
    item = _in_space(session, user_id, ShoppingItem, item_id)
    if item is None:
        return None
    if name is not None:
        item.name = name.strip()
    if quantity is not UNSET:
        item.quantity = _clean(quantity)
    if bought is not None:
        item.bought = bought
    session.commit()
    return item


def delete_shopping_item(session, user_id, item_id):
    item = _in_space(session, user_id, ShoppingItem, item_id)
    if item is None:
        return False
    session.delete(item)
    session.commit()
    return True


def clear_bought(session, user_id, space_id):
    """Apaga os comprados. Devolve quantos apagou."""
    require_member(session, user_id, space_id)
    result = session.execute(
        delete(ShoppingItem).where(
            ShoppingItem.space_id == space_id, ShoppingItem.bought.is_(True)
        )
    )
    session.commit()
    return result.rowcount


# ---------- Casa: receitas ----------


def _ingredients(items):
    """[(nome, quantidade), …] → linhas de RecipeIngredient, sem nomes vazios."""
    return [
        RecipeIngredient(name=name.strip(), quantity=_clean(quantity))
        for name, quantity in items
        if name and name.strip()
    ]


def list_recipes(session, user_id, space_id):
    require_member(session, user_id, space_id)
    query = (
        select(Recipe)
        .where(Recipe.space_id == space_id)
        .options(selectinload(Recipe.ingredients))
        .order_by(func.lower(Recipe.name))
    )
    return session.scalars(query).all()


def create_recipe(session, user_id, space_id, name, ingredients=(), instructions=None):
    """`ingredients` é uma lista de pares (nome, quantidade); a quantidade pode ser None."""
    require_member(session, user_id, space_id)
    recipe = Recipe(
        space_id=space_id,
        name=name.strip(),
        instructions=_clean(instructions),
        ingredients=_ingredients(ingredients),
    )
    session.add(recipe)
    session.commit()
    return recipe


def update_recipe(session, user_id, recipe_id, name, ingredients=(), instructions=None):
    """Substitui a receita toda: nome, ingredientes e modo de fazer."""
    recipe = _in_space(session, user_id, Recipe, recipe_id)
    if recipe is None:
        return None
    recipe.name = name.strip()
    recipe.instructions = _clean(instructions)
    recipe.ingredients = _ingredients(ingredients)  # as antigas saem (delete-orphan)
    session.commit()
    return recipe


def delete_recipe(session, user_id, recipe_id):
    """Apaga a receita e as refeições da ementa que a usavam."""
    recipe = _in_space(session, user_id, Recipe, recipe_id)
    if recipe is None:
        return False
    session.delete(recipe)
    session.commit()
    return True


# ---------- Casa: ementa ----------


def list_meal_plan(session, user_id, space_id, start, end):
    require_member(session, user_id, space_id)
    _check_range(start, end)
    query = (
        select(MealPlanEntry)
        .where(
            MealPlanEntry.space_id == space_id,
            MealPlanEntry.day >= start,
            MealPlanEntry.day <= end,
        )
        .options(selectinload(MealPlanEntry.recipe))
        .order_by(
            MealPlanEntry.day, MealPlanEntry.meal.desc()
        )  # "lunch" antes de "dinner"
    )
    return session.scalars(query).all()


def set_meal(session, user_id, space_id, day, meal, recipe_id=None, text=None):
    """Põe uma receita OU um prato escrito no almoço/jantar de um dia.
    Se já havia alguma coisa nessa refeição, é substituída."""
    require_member(session, user_id, space_id)
    if meal not in MEALS:
        raise ValueError(f"meal must be one of {MEALS}")
    text = _clean(text)
    if (recipe_id is None) == (text is None):
        raise ValueError("Escolhe uma receita ou escreve um prato (só um dos dois).")
    if recipe_id is not None:
        recipe = session.get(Recipe, recipe_id)
        if recipe is None or recipe.space_id != space_id:
            raise ValueError("Unknown recipe id")

    entry = session.scalar(
        select(MealPlanEntry).where(
            MealPlanEntry.space_id == space_id,
            MealPlanEntry.day == day,
            MealPlanEntry.meal == meal,
        )
    )
    if entry is None:
        entry = MealPlanEntry(space_id=space_id, day=day, meal=meal)
        session.add(entry)
    entry.recipe_id, entry.text = recipe_id, text
    session.commit()
    session.refresh(entry)  # carrega a receita nova
    return entry


def delete_meal(session, user_id, entry_id):
    entry = _in_space(session, user_id, MealPlanEntry, entry_id)
    if entry is None:
        return False
    session.delete(entry)
    session.commit()
    return True


def missing_for_menu(session, user_id, space_id, start, end):
    """O alerta da ementa: produtos por comprar na lista que são ingredientes de uma
    receita da ementa entre `start` e `end`. Compara nomes em minúsculas e sem
    espaços à volta ("cebola" e "cebolas" contam como diferentes)."""
    require_member(session, user_id, space_id)
    _check_range(start, end)
    needed = set(
        session.scalars(
            select(func.lower(func.trim(RecipeIngredient.name)))
            .join(MealPlanEntry, MealPlanEntry.recipe_id == RecipeIngredient.recipe_id)
            .where(
                MealPlanEntry.space_id == space_id,
                MealPlanEntry.day >= start,
                MealPlanEntry.day <= end,
            )
        )
    )
    return [
        item.name
        for item in list_shopping(session, user_id, space_id)
        if not item.bought and item.name.strip().lower() in needed
    ]
