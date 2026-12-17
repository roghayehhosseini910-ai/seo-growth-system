-- Inputs shared by retrospective evaluation and current scoring.
-- Seven complete days plus an exact lag. Relative uplift requires positive CTR.
CREATE OR REPLACE VIEW v_ml_inputs AS
SELECT page, date, clicks, impressions, ctr, avg_position,
       ctr_7d_ago, pos_7d_ago, impr_7d_ago, clicks_7d_ago,
       ctr - ctr_7d_ago AS ctr_delta_7d,
       pos_7d_ago - avg_position AS pos_improve_7d,
       impressions - impr_7d_ago AS impr_delta_7d,
       clicks - clicks_7d_ago AS clicks_delta_7d,
       ctr_ma_7d, pos_ma_7d, impr_ma_7d, clicks_ma_7d,
       ctr_vol_7d, pos_vol_7d
FROM v_gsc_page_features
WHERE page IS NOT NULL AND observed_days = 7 AND position_days = 7
  AND ctr_7d_ago IS NOT NULL AND pos_7d_ago IS NOT NULL
  AND clicks_7d_ago IS NOT NULL AND impr_7d_ago > 0
  AND impressions > 0 AND ctr > 0;

-- Append label_date to the existing export so the training boundary is auditable.
CREATE OR REPLACE VIEW v_ml_training_dataset AS
SELECT i.*, y.ctr::numeric AS ctr_t_plus_14,
       y.avg_position::numeric AS pos_t_plus_14,
       (y.ctr >= i.ctr * 1.05)::int AS label_ctr_uplift_14d,
       (y.avg_position <= i.avg_position - 1.0)::int AS label_pos_uplift_14d,
       y.date AS label_date
FROM v_ml_inputs i
JOIN v_gsc_page_daily y ON y.page = i.page AND y.date = i.date + 14
WHERE y.ctr IS NOT NULL AND y.avg_position IS NOT NULL;

-- Never fall back to an older date just because the newest one is incomplete.
CREATE OR REPLACE VIEW v_ml_current AS
SELECT * FROM v_ml_inputs
WHERE date = (SELECT MAX(date) FROM v_gsc_page_daily);

\copy (SELECT * FROM v_ml_training_dataset ORDER BY page, date) TO '/data/ml_training.csv' CSV HEADER
\copy (SELECT * FROM v_ml_current ORDER BY page) TO '/data/ml_current.csv' CSV HEADER
