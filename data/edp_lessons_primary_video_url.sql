ALTER TABLE edp_lessons
ADD COLUMN IF NOT EXISTS primary_video_url character varying(500);
