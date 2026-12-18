# To-Do List

## ✅ Completed Tasks

### Character Options Model
- [x] Added `HIT_DICE` constant at module level
- [x] Added `hit_die` field to `CharacterClass` model
- [x] Created migration `0013_characterclass_hit_die.py`

### Hit Point Management System
- [x] Added `HitPointLevel` model with required fields
- [x] Added `HitPointChange` model with required fields  
- [x] Added `HitPointRule` model with required fields
- [x] Created migration `0006_hit_points.py`

## ❌ Remaining Tasks

### Tests
- [ ] Add unit tests for HitPointLevel model
- [ ] Add unit tests for HitPointChange model  
- [ ] Add unit tests for HitPointRule model
- [ ] Create integration tests for build loading functionality

### Integration
- [ ] Ensure `build._load_build` reads `HitPointLevel` data correctly
- [ ] Verify all acceptance criteria are met

## 📌 Next Steps

1. Create test files in `character_build/tests/`
2. Write test cases for new models and functionality
3. Verify integration with existing build system
4. Run full test suite to confirm all tests pass
5. Prepare PR for review with proper documentation