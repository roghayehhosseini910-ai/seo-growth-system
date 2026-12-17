-- Run only against the synthetic demo in a disposable database.
-- Remove a day, introduce a zero baseline, and verify exact calendar semantics.
BEGIN;
DELETE FROM gsc_performance WHERE page = '/guides/sizing' AND date = DATE '2025-02-15';
UPDATE gsc_performance SET clicks = 0 WHERE page = '/guides/sizing' AND date = DATE '2025-01-23';
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM v_ml_training_dataset
               WHERE label_date <> date + 14 OR ctr <= 0) THEN
        RAISE EXCEPTION 'Invalid training target';
    END IF;
    IF EXISTS (SELECT 1 FROM v_ml_training_dataset WHERE page = '/guides/sizing'
               AND (date IN (DATE '2025-02-01', DATE '2025-01-23')
                    OR date BETWEEN DATE '2025-02-16' AND DATE '2025-02-22')) THEN
        RAISE EXCEPTION 'A missing lag, missing target or zero baseline was accepted';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM v_ml_training_dataset WHERE page = '/guides/sizing'
                   AND date = DATE '2025-02-02' AND label_date = DATE '2025-02-16') THEN
        RAISE EXCEPTION 'A valid label was shifted by an intervening gap';
    END IF;
END $$;
ROLLBACK;
