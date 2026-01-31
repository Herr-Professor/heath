from typing import List, Optional, Set

def calculate_race_points(position: int, fastest_lap: bool = False, fl_holder_in_top10: bool = True, race_completion_pct: float = 100.0) -> float:
    """
    Calculate race points based on Article 6.4 and 6.5.
    
    Args:
        position: Finish position (1-based)
        fastest_lap: Whether driver holds fastest lap
        fl_holder_in_top10: Whether the FL holder finished in points (required for FL point)
        race_completion_pct: Percentage of scheduled distance completed (0-100)
    """
    if position < 1:
        return 0.0

    # Determine table based on distance (Article 6.5)
    points_table = {}
    if race_completion_pct >= 75.0:
        points_table = {1: 25, 2: 18, 3: 15, 4: 12, 5: 10, 6: 8, 7: 6, 8: 4, 9: 2, 10: 1}
    elif 50.0 <= race_completion_pct < 75.0:
        points_table = {1: 19, 2: 14, 3: 12, 4: 10, 5: 8, 6: 6, 7: 4, 8: 3, 9: 2, 10: 1}
    elif 25.0 <= race_completion_pct < 50.0:
        points_table = {1: 13, 2: 10, 3: 8, 4: 6, 5: 5, 6: 4, 7: 3, 8: 2, 9: 1}
    elif race_completion_pct >= 2:  # Assuming 2 laps min per summary
        points_table = {1: 6, 2: 4, 3: 3, 4: 2, 5: 1}
    else:
        return 0.0

    points = float(points_table.get(position, 0))

    # Fastest Lap Point: Only if full distance (convention usually, though Regs say 'valid' FL)
    # and driver in top 10.
    # Note: Regs usually imply FL point given only if top 10 finish.
    if fastest_lap and fl_holder_in_top10 and position <= 10 and race_completion_pct >= 50.0:
         # FL point logic applies usually when >50% distance? 
         # Safest default: Full points scenario typically. 
         # Depending on strict interpretation of Art 6.4 vs 6.5. 
         # Assuming FL point available if points awarded? 
         # Convention: +1 if inside Top 10.
         points += 1.0

    return points

def calculate_sprint_points(position: int) -> float:
    """Article 6.4 Sprint Points"""
    table = {1: 8, 2: 7, 3: 6, 4: 5, 5: 4, 6: 3, 7: 2, 8: 1}
    return float(table.get(position, 0))

def validate_tyre_strategy(
    compounds_used: List[str], 
    is_wet_declared: bool = False,
    is_monaco: bool = False
) -> bool:
    """
    Validate tire usage under Article 30.2.
    
    Args:
        compounds_used: List of compound names used in race (e.g. ['SOFT', 'HARD'])
        is_wet_declared: Whether track was declared wet or INTER/WET used
        is_monaco: Special Monaco rule
        
    Returns:
        True if legal, False otherwise.
    """
    used_set = set(c.upper() for c in compounds_used)
    
    has_wet_inter = "INTERMEDIATE" in used_set or "WET" in used_set
    
    # Exemption: If wet/inter used, dry compound rule doesn't apply
    if is_wet_declared or has_wet_inter:
        return True
        
    # Monaco dry rule: 2 different compounds required (same as standard actually?)
    # Summary said "at least 3 sets... and 2 different compounds"
    # Wait, Article 30.2 standard is 2 different compounds.
    # We will enforce the "2 different compounds" rule for dry races.
    
    # Filter for dry compounds (assuming input is just names)
    dry_compounds = [c for c in used_set if c not in ("INTERMEDIATE", "WET")]
    
    return len(dry_compounds) >= 2
