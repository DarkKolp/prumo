# ruff: noqa: F401
# A lista pública dos serviços: o resto da app faz `from app import services`.
from app.models import Space
from app.services.common import (
    MAX_RANGE_DAYS,
    UNSET,
    NotMemberError,
    lisbon_day,
    require_member,
)
from app.services.home import (
    MEALS,
    add_shopping_item,
    clear_bought,
    create_recipe,
    delete_meal,
    delete_recipe,
    delete_shopping_item,
    list_meal_plan,
    list_recipes,
    list_shopping,
    missing_for_menu,
    set_meal,
    update_recipe,
    update_shopping_item,
)
from app.services.memory import (
    MAX_MEMORY_LENGTH,
    create_memory,
    delete_memory,
    list_memories,
)
from app.services.routines import (
    PERIODS,
    DayProgress,
    RoutineProgress,
    add_routine_step,
    add_to_count,
    create_routine,
    delete_routine,
    list_routines,
    monday_of,
    update_routine,
)
from app.services.spaces import (
    add_member,
    create_shared_space,
    ensure_user,
    list_members,
    list_spaces,
    remove_member,
)
from app.services.tasks import (
    MAX_REPEAT_DAYS,
    SCOPES,
    Scope,
    UnknownTagError,
    complete_task,
    create_repeating_tasks,
    create_task,
    delete_task,
    get_or_create_tag,
    get_repetition,
    list_tags,
    list_tasks_between,
    list_tasks_by_day,
    move_to_tomorrow,
    set_repetition,
    update_task,
)
from app.services.today import list_today

MAX_MEMORIES_PER_SPACE = 50
