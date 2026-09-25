-- Update DamageModifier = 1 for those whose value is less than 1
UPDATE creature_template_difficulty
SET DamageModifier = 1
WHERE DamageModifier < 1;

-- Update HealthModifier = 1 for those whose value is less than 1
UPDATE creature_template_difficulty
SET HealthModifier = 1
WHERE HealthModifier < 1; 
