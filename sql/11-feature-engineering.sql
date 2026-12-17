-- Lags mean elapsed calendar days, including on sparse page histories.
-- v_gsc_page_daily contains at most one observation per page and date.
CREATE OR REPLACE VIEW v_gsc_page_features AS
SELECT d.date, d.page,
       d.clicks::numeric AS clicks, d.impressions::numeric AS impressions,
       d.ctr::numeric AS ctr, d.avg_position::numeric AS avg_position,
       w.ctr AS ctr_7d_ago, f.ctr AS ctr_14d_ago,
       w.avg_position AS pos_7d_ago,
       w.impressions AS impr_7d_ago, w.clicks AS clicks_7d_ago,
       AVG(d.ctr) OVER week AS ctr_ma_7d,
       AVG(d.avg_position) OVER week AS pos_ma_7d,
       AVG(d.impressions) OVER week AS impr_ma_7d,
       AVG(d.clicks) OVER week AS clicks_ma_7d,
       STDDEV_SAMP(d.ctr) OVER week AS ctr_vol_7d,
       STDDEV_SAMP(d.avg_position) OVER week AS pos_vol_7d,
       COUNT(d.ctr) OVER week AS observed_days,
       COUNT(d.avg_position) OVER week AS position_days
FROM v_gsc_page_daily d
LEFT JOIN v_gsc_page_daily w ON w.page = d.page AND w.date = d.date - 7
LEFT JOIN v_gsc_page_daily f ON f.page = d.page AND f.date = d.date - 14
WINDOW week AS (
    PARTITION BY d.page ORDER BY d.date
    RANGE BETWEEN INTERVAL '6 days' PRECEDING AND CURRENT ROW
);
