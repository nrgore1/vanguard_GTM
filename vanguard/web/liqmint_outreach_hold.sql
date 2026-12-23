-- Apply as database owner after confirming the two exact rows.
-- Application users have no release path. A separately authorized, audited
-- operator migration is required to change the hold policy.
BEGIN;
SET LOCAL lock_timeout = '5s';
DO $verify$
BEGIN
    IF (SELECT count(*) FROM public.tasks WHERE
          (task_id,property_id) IN (('LQI-M001','liqmint-institutional'),('LQR-M001','liqmint'))
          AND status='Blocked') <> 2 THEN
        RAISE EXCEPTION 'Both canonical outreach tasks must already be blocked';
    END IF;
END;
$verify$;
CREATE OR REPLACE FUNCTION public.enforce_liqmint_outreach_hold() RETURNS trigger
LANGUAGE plpgsql SET search_path=pg_catalog AS $body$
BEGIN
    IF TG_OP <> 'INSERT' THEN
        IF (OLD.task_id,OLD.property_id) IN (('LQI-M001','liqmint-institutional'),('LQR-M001','liqmint')) THEN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'LiqMint outreach task is locked' USING ERRCODE='23514';
            END IF;
            IF NEW IS DISTINCT FROM OLD THEN
                RAISE EXCEPTION 'LiqMint outreach task is locked' USING ERRCODE='23514';
            END IF;
        END IF;
    END IF;
    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    IF (NEW.task_id,NEW.property_id) IN (('LQI-M001','liqmint-institutional'),('LQR-M001','liqmint'))
       AND (TG_OP='INSERT' OR NEW.status IS DISTINCT FROM 'Blocked') THEN
        RAISE EXCEPTION 'LiqMint outreach task is locked' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END;
$body$;
DROP TRIGGER IF EXISTS enforce_liqmint_outreach_hold ON public.tasks;
CREATE TRIGGER enforce_liqmint_outreach_hold
BEFORE INSERT OR UPDATE OR DELETE ON public.tasks
FOR EACH ROW EXECUTE FUNCTION public.enforce_liqmint_outreach_hold();
COMMIT;
