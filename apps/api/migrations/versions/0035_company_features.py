"""A company's own list of features (backlog E8-6, enterprise agreements).

Staff could already agree a price and monthly credits with one company when putting it on a plan.
``platform_plan_start`` now also takes the features agreed with that company; left empty, the
company gets the plan's own list, as before. The list is kept on the company's plan row (it already
had a copy of the plan's list), so ``plan_allows`` needs no change. Calls with the old six arguments
still work (the new one has a default). ``platform_plan_features`` changes only the features of a
company's current plan (price, credits and month unchanged, no credits given), and the staff
company list shows each company's features.

What applying it does (upgrade):

* ``ALTER TABLE c2c.org_plans ADD CONSTRAINT org_plans_features_known``: every company plan's
  feature list may hold only ai_requests, files and reports. Postgres checks the existing rows
  when it is added: the migration stops, changing nothing, if one holds another name. No row is
  changed.
* ``DROP FUNCTION c2c.platform_plan_start`` (six arguments), then created again with a seventh,
  ``p_features``. Only the function is replaced; no plan, credit or company row is touched.
* ``DROP FUNCTION c2c.platform_org_plans()``, then created again with one more column,
  ``features``. Read-only apart from the monthly credit renewal it already did.
* ``CREATE FUNCTION c2c.platform_plan_features``: new. It holds an ``UPDATE c2c.org_plans`` of
  the ``features`` column of one company's current plan, run only when staff call it, never by
  the migration. ``platform_plan_start`` keeps its existing ``UPDATE c2c.org_plans`` (ending the
  old plan), likewise run only when called.
* No DELETE. Applying the migration changes no data.

Undo (downgrade): drops ``platform_plan_features``; drops and creates again ``platform_org_plans``
and ``platform_plan_start`` as they were in 0031; drops the constraint. No data is changed: feature
lists set meanwhile stay on the plan rows.
"""

from alembic import op

revision = "0035_company_features"
down_revision = "0034_finished_dates"
branch_labels = None
depends_on = None

UP = r"""ALTER TABLE c2c.org_plans ADD CONSTRAINT org_plans_features_known CHECK (features <@ ARRAY['ai_requests', 'files', 'reports']);
DROP FUNCTION c2c.platform_plan_start(uuid, text, integer, numeric, text, text);
-- Puts a company on a plan, ending the one it had, and gives the first month's credits. Price,
-- credits and features can be agreed for this company alone (left empty: the plan's own). The
-- same key twice changes nothing the second time.
CREATE FUNCTION c2c.platform_plan_start(
  p_org uuid, p_plan text, p_monthly_cents integer, p_monthly_credits numeric, p_note text, p_key text,
  p_features text[] DEFAULT NULL)
RETURNS TABLE (id uuid, applied boolean)

LANGUAGE plpgsql SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
#variable_conflict use_column
DECLARE
  v_plan c2c.plans%ROWTYPE;
  v_id uuid;
  v_org uuid;
BEGIN
  PERFORM c2c._plan_staff();
  PERFORM pg_advisory_xact_lock(hashtextextended('c2c.org_plan:' || p_org, 0));
  SELECT op.id, op.org_id INTO v_id, v_org FROM c2c.org_plans op WHERE op.request_key = p_key;
  IF FOUND THEN
    IF v_org <> p_org THEN RAISE EXCEPTION 'plan_key_reused' USING ERRCODE = '22023'; END IF;
    RETURN QUERY SELECT v_id, false;
    RETURN;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM c2c.organizations o WHERE o.id = p_org AND o.deleted_at IS NULL) THEN
    RAISE EXCEPTION 'plan_org_not_found' USING ERRCODE = 'P0002';
  END IF;
  SELECT * INTO v_plan FROM c2c.plans p WHERE p.key = p_plan;
  IF NOT FOUND OR NOT v_plan.available THEN
    RAISE EXCEPTION 'plan_not_available' USING ERRCODE = '22023';
  END IF;
  IF coalesce(p_monthly_cents, v_plan.monthly_cents) IS NULL THEN
    RAISE EXCEPTION 'plan_price_missing' USING ERRCODE = '22023';
  END IF;
  IF coalesce(p_monthly_credits, v_plan.monthly_credits) IS NULL THEN
    RAISE EXCEPTION 'plan_credits_missing' USING ERRCODE = '22023';
  END IF;
  IF p_features IS NOT NULL AND NOT p_features <@ ARRAY['ai_requests', 'files', 'reports'] THEN
    RAISE EXCEPTION 'plan_feature_unknown' USING ERRCODE = '22023';
  END IF;
  PERFORM c2c._plan_renew(p_org);  -- months already begun belong to the old plan
  UPDATE c2c.org_plans op SET ended_at = now(), end_reason = 'Moved to the plan ' || v_plan.name
    WHERE op.org_id = p_org AND op.ended_at IS NULL;
  INSERT INTO c2c.org_plans (org_id, plan_key, plan_name, monthly_cents, setup_cents, monthly_credits,
                             carry_over, features, note, request_key, started_by)
  VALUES (p_org, v_plan.key, v_plan.name, coalesce(p_monthly_cents, v_plan.monthly_cents), v_plan.setup_cents,
          coalesce(p_monthly_credits, v_plan.monthly_credits), v_plan.carry_over, CASE WHEN p_features IS NULL THEN v_plan.features ELSE coalesce((SELECT array_agg(DISTINCT f ORDER BY f) FROM unnest(p_features) f), ARRAY[]::text[]) END,
          nullif(trim(p_note), ''), p_key, c2c.current_user_id())
  RETURNING c2c.org_plans.id INTO v_id;
  PERFORM c2c._plan_renew(p_org);
  RETURN QUERY SELECT v_id, true;
END $f$;
REVOKE ALL ON FUNCTION c2c.platform_plan_start(uuid, text, integer, numeric, text, text, text[]) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION c2c.platform_plan_start(uuid, text, integer, numeric, text, text, text[]) TO c2c_app;

-- The staff company list also shows each company's features (so they can be changed).
DROP FUNCTION c2c.platform_org_plans();
CREATE FUNCTION c2c.platform_org_plans()
RETURNS TABLE (org_id uuid, plan_key text, plan_name text, monthly_credits numeric, next_credits_at timestamptz,
               features text[])

LANGUAGE plpgsql SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
#variable_conflict use_column
DECLARE v_org uuid;
BEGIN
  IF NOT c2c.has_platform_permission('platform.orgs.read') THEN
    RAISE EXCEPTION 'platform_permission_denied' USING ERRCODE = '42501';
  END IF;
  FOR v_org IN SELECT p.org_id FROM c2c.org_plans p JOIN c2c.organizations o ON o.id = p.org_id
                WHERE p.ended_at IS NULL AND o.deleted_at IS NULL
                  AND p.started_at + make_interval(months => p.months_given) <= now() ORDER BY p.org_id LOOP
    PERFORM c2c._plan_renew(v_org);
  END LOOP;
  RETURN QUERY
    SELECT p.org_id, p.plan_key, p.plan_name, p.monthly_credits,
           p.started_at + make_interval(months => p.months_given), p.features
      FROM c2c.org_plans p WHERE p.ended_at IS NULL;
END $f$;

REVOKE ALL ON FUNCTION c2c.platform_org_plans() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION c2c.platform_org_plans() TO c2c_app;

-- Changes only the features of a company's current plan: price, credits and the month stay as they
-- are, and no credits are given. Returns the list it had, or NULL when the company has no plan.
CREATE FUNCTION c2c.platform_plan_features(p_org uuid, p_features text[], p_reason text) RETURNS text[]
LANGUAGE plpgsql SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
DECLARE v_old text[];
BEGIN
  PERFORM c2c._plan_staff();
  IF coalesce(char_length(trim(p_reason)), 0) < 3 THEN
    RAISE EXCEPTION 'plan_reason_missing' USING ERRCODE = '22023';
  END IF;
  IF p_features IS NULL OR NOT p_features <@ ARRAY['ai_requests', 'files', 'reports'] THEN
    RAISE EXCEPTION 'plan_feature_unknown' USING ERRCODE = '22023';
  END IF;
  PERFORM pg_advisory_xact_lock(hashtextextended('c2c.org_plan:' || p_org, 0));
  SELECT op.features INTO v_old FROM c2c.org_plans op WHERE op.org_id = p_org AND op.ended_at IS NULL FOR UPDATE;
  IF NOT FOUND THEN RETURN NULL; END IF;
  UPDATE c2c.org_plans op
     SET features = coalesce((SELECT array_agg(DISTINCT f ORDER BY f) FROM unnest(p_features) f), ARRAY[]::text[])
   WHERE op.org_id = p_org AND op.ended_at IS NULL;
  RETURN v_old;
END $f$;
REVOKE ALL ON FUNCTION c2c.platform_plan_features(uuid, text[], text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION c2c.platform_plan_features(uuid, text[], text) TO c2c_app;
"""

DOWN = r"""DROP FUNCTION c2c.platform_plan_features(uuid, text[], text);
DROP FUNCTION c2c.platform_org_plans();
CREATE FUNCTION c2c.platform_org_plans()
RETURNS TABLE (org_id uuid, plan_key text, plan_name text, monthly_credits numeric, next_credits_at timestamptz)

LANGUAGE plpgsql SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
#variable_conflict use_column
DECLARE v_org uuid;
BEGIN
  IF NOT c2c.has_platform_permission('platform.orgs.read') THEN
    RAISE EXCEPTION 'platform_permission_denied' USING ERRCODE = '42501';
  END IF;
  FOR v_org IN SELECT p.org_id FROM c2c.org_plans p JOIN c2c.organizations o ON o.id = p.org_id
                WHERE p.ended_at IS NULL AND o.deleted_at IS NULL
                  AND p.started_at + make_interval(months => p.months_given) <= now() ORDER BY p.org_id LOOP
    PERFORM c2c._plan_renew(v_org);
  END LOOP;
  RETURN QUERY
    SELECT p.org_id, p.plan_key, p.plan_name, p.monthly_credits,
           p.started_at + make_interval(months => p.months_given)
      FROM c2c.org_plans p WHERE p.ended_at IS NULL;
END $f$;

REVOKE ALL ON FUNCTION c2c.platform_org_plans() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION c2c.platform_org_plans() TO c2c_app;
DROP FUNCTION c2c.platform_plan_start(uuid, text, integer, numeric, text, text, text[]);
CREATE FUNCTION c2c.platform_plan_start(
  p_org uuid, p_plan text, p_monthly_cents integer, p_monthly_credits numeric, p_note text, p_key text)
RETURNS TABLE (id uuid, applied boolean)

LANGUAGE plpgsql SECURITY DEFINER SET search_path = c2c, pg_temp
AS $f$
#variable_conflict use_column
DECLARE
  v_plan c2c.plans%ROWTYPE;
  v_id uuid;
  v_org uuid;
BEGIN
  PERFORM c2c._plan_staff();
  PERFORM pg_advisory_xact_lock(hashtextextended('c2c.org_plan:' || p_org, 0));
  SELECT op.id, op.org_id INTO v_id, v_org FROM c2c.org_plans op WHERE op.request_key = p_key;
  IF FOUND THEN
    IF v_org <> p_org THEN RAISE EXCEPTION 'plan_key_reused' USING ERRCODE = '22023'; END IF;
    RETURN QUERY SELECT v_id, false;
    RETURN;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM c2c.organizations o WHERE o.id = p_org AND o.deleted_at IS NULL) THEN
    RAISE EXCEPTION 'plan_org_not_found' USING ERRCODE = 'P0002';
  END IF;
  SELECT * INTO v_plan FROM c2c.plans p WHERE p.key = p_plan;
  IF NOT FOUND OR NOT v_plan.available THEN
    RAISE EXCEPTION 'plan_not_available' USING ERRCODE = '22023';
  END IF;
  IF coalesce(p_monthly_cents, v_plan.monthly_cents) IS NULL THEN
    RAISE EXCEPTION 'plan_price_missing' USING ERRCODE = '22023';
  END IF;
  IF coalesce(p_monthly_credits, v_plan.monthly_credits) IS NULL THEN
    RAISE EXCEPTION 'plan_credits_missing' USING ERRCODE = '22023';
  END IF;
  
  PERFORM c2c._plan_renew(p_org);  -- months already begun belong to the old plan
  UPDATE c2c.org_plans op SET ended_at = now(), end_reason = 'Moved to the plan ' || v_plan.name
    WHERE op.org_id = p_org AND op.ended_at IS NULL;
  INSERT INTO c2c.org_plans (org_id, plan_key, plan_name, monthly_cents, setup_cents, monthly_credits,
                             carry_over, features, note, request_key, started_by)
  VALUES (p_org, v_plan.key, v_plan.name, coalesce(p_monthly_cents, v_plan.monthly_cents), v_plan.setup_cents,
          coalesce(p_monthly_credits, v_plan.monthly_credits), v_plan.carry_over, v_plan.features,
          nullif(trim(p_note), ''), p_key, c2c.current_user_id())
  RETURNING c2c.org_plans.id INTO v_id;
  PERFORM c2c._plan_renew(p_org);
  RETURN QUERY SELECT v_id, true;
END $f$;
REVOKE ALL ON FUNCTION c2c.platform_plan_start(uuid, text, integer, numeric, text, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION c2c.platform_plan_start(uuid, text, integer, numeric, text, text) TO c2c_app;
ALTER TABLE c2c.org_plans DROP CONSTRAINT org_plans_features_known;
"""


def _exec(sql: str) -> None:
    from sqlalchemy.util import await_only

    await_only(op.get_bind().connection.dbapi_connection.driver_connection.execute(sql))


def upgrade() -> None:
    _exec(UP)


def downgrade() -> None:
    _exec(DOWN)
