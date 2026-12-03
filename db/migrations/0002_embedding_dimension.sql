-- DESIGN 5.33 (17 Nov 2026): the embedding column gets the chosen model's dimension.
-- openai/text-embedding-3-small, 1536 floats. Valid while every value is null (a fresh column).
ALTER TABLE section_text ALTER COLUMN embedding TYPE public.vector(1536);
