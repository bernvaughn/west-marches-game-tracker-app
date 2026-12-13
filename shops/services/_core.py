def parse_place_key(place_key: str, club) -> tuple[type | None, int | None]:
    """
    Parse a place key like 'shop:12' or '5' (meaning shop:5) into a model class and ID.
    
    Returns:
        (model_class, id) where model_class is the actual model class or None if invalid
        id is the integer ID or None if invalid
    """
    place_key = place_key.strip()
    
    # Handle bare integers as shop IDs for backward compatibility
    if place_key.isdigit():
        try:
            shop_id = int(place_key)
            shop = Shop.objects.for_club(club).filter(pk=shop_id).first()
            if shop:
                return Shop, shop_id
        except (ValueError, Shop.DoesNotExist):
            return None, None
    
    # Handle keys with colon format: "type:id"
    if ":" in place_key:
        parts = place_key.split(":", 1)
        if len(parts) != 2:
            return None, None
            
        kind, key_str = parts[0].lower(), parts[1].strip()
        
        # Map kind to model class
        model_map = {
            "shop": Shop,
            "quest": Quest,
            "downtime": DowntimeAction,
            "cartographer": TownFixture,
            "graveyard": TownFixture,
        }
        
        model_class = model_map.get(kind)
        if not model_class:
            return None, None
            
        try:
            # Try to get the instance
            if kind == "shop":
                # Special case: shop key is just the ID
                shop_id = int(key_str)
                shop = Shop.objects.for_club(club).filter(pk=shop_id).first()
                if shop:
                    return Shop, shop_id
            elif kind in ("quest", "downtime"):
                # These use numeric IDs
                obj_id = int(key_str)
                if kind == "quest":
                    obj = Quest.objects.for_club(club).filter(pk=obj_id).first()
                else:  # downtime
                    obj = DowntimeAction.objects.for_club(club).filter(pk=obj_id).first()
                if obj:
                    return model_class, obj_id
            else:  # TownFixture (cartographer, graveyard)
                # These use the kind as identifier, not an ID
                if kind in ("cartographer", "graveyard"):
                    # These are fixed kinds, no ID to parse
                    # But we still need to validate it belongs to the club
                    obj, created = TownFixture.objects.get_or_create(
                        club=club,
                        kind=kind,
                        defaults={"building": Building.TOWER, "street_position": 0}
                    )
                    # Return the model class and a dummy ID (we use kind as identifier)
                    return model_class, 1  # dummy ID, since we work with the actual object
        except (ValueError, TownFixture.DoesNotExist):
            return None, None
    
    return None, None