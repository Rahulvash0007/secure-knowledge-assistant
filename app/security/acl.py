def visible_teams(team: str) -> tuple[str, ...]:
    """Teams whose documents this caller may see. General sees shared documents only."""
    if team == "hr":
        return ("hr", "all")
    if team == "finance":
        return ("finance", "all")
    return ("all",)
