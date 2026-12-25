"""A company's own list of features (backlog E8-6, enterprise agreements).

Staff could already agree a price and monthly credits with one company when putting it on a plan.
``platform_plan_start`` now also takes the features agreed with that company; left empty, the
company gets the plan's own list, as before. The list is kept on the company's plan row (it already
had a copy of the plan's list), so ``plan_allows`` needs no change. A CHECK keeps those lists to
the features the API really checks. Calls with the old six arguments still work (the new one has a
default). ``platform_plan_features`` changes only the features of a company's current plan (price,
credits and month unchanged, no credits given), and the staff company list shows each company's
features. Additive.
"""

from alembic import op

revision = "0035_company_features"
down_revision = "0034_finished_dates"
branch_labels = None
depends_on = None

FEATURES = "'ai_requests', 'files', 'reports'"

_START_BODY = """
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
  {features_check}
  PERFORM c2c._plan_renew(p_org);  -- months already begun belong to the old plan
  UPDATE c2c.org_plans op SET ended_at = now(), end_reason = 'Moved to the plan ' || v_plan.name
    WHERE op.org_id = p_org AND op.ended_at IS NULL;
  INSERT INTO c2c.org_plans (org_id, plan_key, plan_name, monthly_cents, setup_cents, monthly_credits,
                             carry_over, features, note, request_key, started_by)
  VALUES (p_org, v_plan.key, v_plan.name, coalesce(p_monthly_cents, v_plan.monthly_cents), v_plan.setup_cents,
          coalesce(p_monthly_credits, v_plan.monthly_credits), v_plan.carry_over, {features},
          nullif(trim(p_note), ''), p_key, c2c.current_user_id())
  RETURNING c2c.org_plans.id INTO v_id;
  PERFORM c2c._plan_renew(p_org);
  RETURN QUERY SELECT v_id, true;
END $f$;
"""

_CHECK = (
    f"IF p_features IS NOT NULL AND NOT p_features <@ ARRAY[{FEATURES}] THEN\n"
    "    RAISE EXCEPTION 'plan_feature_unknown' USING ERRCODE = '22023';\n  END IF;"
)
# Agreed list, sorted and without repeats; an empty list is kept empty (nothing included).
_OWN = (
    "CASE WHEN p_features IS NULL THEN v_plan.features "
    "ELSE coalesce((SELECT array_agg(DISTINCT f ORDER BY f) FROM unnest(p_features) f), ARRAY[]::text[]) END"
)

_MORE_UP = (
    "\n-- The staff company list also shows each company's features (so they can be changed).\nDROP FUNCTION c2c.platform_org_plans();\nCREATE FUNCTION c2c.platform_org_plans()\nRETURNS TABLE (org_id uuid, plan_key text, plan_name text, monthly_credits numeric, next_credits_at timestamptz,\n               features text[])\n\nLANGUAGE plpgsql SECURITY DEFINER SET search_path = c2c, pg_temp\nAS $f$\n#variable_conflict use_column\nDECLARE v_org uuid;\nBEGIN\n  IF NOT c2c.has_platform_permission('platform.orgs.read') THEN\n    RAISE EXCEPTION 'platform_permission_denied' USING ERRCODE = '42501';\n  END IF;\n  FOR v_org IN SELECT p.org_id FROM c2c.org_plans p JOIN c2c.organizations o ON o.id = p.org_id\n                WHERE p.ended_at IS NULL AND o.deleted_at IS NULL\n                  AND p.started_at + make_interval(months => p.months_given) <= now() ORDER BY p.org_id LOOP\n    PERFORM c2c._plan_renew(v_org);\n  END LOOP;\n  RETURN QUERY\n    SELECT p.org_id, p.plan_key, p.plan_name, p.monthly_credits,\n           p.started_at + make_interval(months => p.months_given), p.features\n      FROM c2c.org_plans p WHERE p.ended_at IS NULL;\nEND $f$;\n\nREVOKE ALL ON FUNCTION c2c.platform_org_plans() FROM PUBLIC;\nGRANT EXECUTE ON FUNCTION c2c.platform_org_plans() TO c2c_app;\n\n-- Changes only the features of a company's current plan: price, credits and the month stay as they\n-- are, and no credits are given. Returns the list it had, or NULL when the company has no plan.\nCREATE FUNCTION c2c.platform_plan_features(p_org uuid, p_features text[], p_reason text) RETURNS text[]\nLANGUAGE plpgsql SECURITY DEFINER SET search_path = c2c, pg_temp\nAS $f$\nDECLARE v_old text[];\nBEGIN\n  PERFORM c2c._plan_staff();\n  IF coalesce(char_length(trim(p_reason)), 0) < 3 THEN\n    RAISE EXCEPTION 'plan_reason_missing' USING ERRCODE = '22023';\n  END IF;\n  IF p_features IS NULL OR NOT p_features <@ ARRAY["
    + FEATURES
    + "] THEN\n    RAISE EXCEPTION 'plan_feature_unknown' USING ERRCODE = '22023';\n  END IF;\n  PERFORM pg_advisory_xact_lock(hashtextextended('c2c.org_plan:' || p_org, 0));\n  SELECT op.features INTO v_old FROM c2c.org_plans op WHERE op.org_id = p_org AND op.ended_at IS NULL FOR UPDATE;\n  IF NOT FOUND THEN RETURN NULL; END IF;\n  UPDATE c2c.org_plans op\n     SET features = coalesce((SELECT array_agg(DISTINCT f ORDER BY f) FROM unnest(p_features) f), ARRAY[]::text[])\n   WHERE op.org_id = p_org AND op.ended_at IS NULL;\n  RETURN v_old;\nEND $f$;\nREVOKE ALL ON FUNCTION c2c.platform_plan_features(uuid, text[], text) FROM PUBLIC;\nGRANT EXECUTE ON FUNCTION c2c.platform_plan_features(uuid, text[], text) TO c2c_app;\n"
)
_MORE_DOWN = "DROP FUNCTION c2c.platform_plan_features(uuid, text[], text);\nDROP FUNCTION c2c.platform_org_plans();\nCREATE FUNCTION c2c.platform_org_plans()\nRETURNS TABLE (org_id uuid, plan_key text, plan_name text, monthly_credits numeric, next_credits_at timestamptz)\n\nLANGUAGE plpgsql SECURITY DEFINER SET search_path = c2c, pg_temp\nAS $f$\n#variable_conflict use_column\nDECLARE v_org uuid;\nBEGIN\n  IF NOT c2c.has_platform_permission('platform.orgs.read') THEN\n    RAISE EXCEPTION 'platform_permission_denied' USING ERRCODE = '42501';\n  END IF;\n  FOR v_org IN SELECT p.org_id FROM c2c.org_plans p JOIN c2c.organizations o ON o.id = p.org_id\n                WHERE p.ended_at IS NULL AND o.deleted_at IS NULL\n                  AND p.started_at + make_interval(months => p.months_given) <= now() ORDER BY p.org_id LOOP\n    PERFORM c2c._plan_renew(v_org);\n  END LOOP;\n  RETURN QUERY\n    SELECT p.org_id, p.plan_key, p.plan_name, p.monthly_credits,\n           p.started_at + make_interval(months => p.months_given)\n      FROM c2c.org_plans p WHERE p.ended_at IS NULL;\nEND $f$;\n\nREVOKE ALL ON FUNCTION c2c.platform_org_plans() FROM PUBLIC;\nGRANT EXECUTE ON FUNCTION c2c.platform_org_plans() TO c2c_app;\n"

UP = (
    f"ALTER TABLE c2c.org_plans ADD CONSTRAINT org_plans_features_known CHECK (features <@ ARRAY[{FEATURES}]);\n"
    "DROP FUNCTION c2c.platform_plan_start(uuid, text, integer, numeric, text, text);\n"
    "-- Puts a company on a plan, ending the one it had, and gives the first month's credits. Price,\n"
    "-- credits and features can be agreed for this company alone (left empty: the plan's own). The\n"
    "-- same key twice changes nothing the second time.\n"
    "CREATE FUNCTION c2c.platform_plan_start(\n"
    "  p_org uuid, p_plan text, p_monthly_cents integer, p_monthly_credits numeric, p_note text, p_key text,\n"
    "  p_features text[] DEFAULT NULL)\n"
    "RETURNS TABLE (id uuid, applied boolean)\n"
    + _START_BODY.format(features_check=_CHECK, features=_OWN)
    + "REVOKE ALL ON FUNCTION c2c.platform_plan_start(uuid, text, integer, numeric, text, text, text[]) FROM PUBLIC;\n"
    "GRANT EXECUTE ON FUNCTION c2c.platform_plan_start(uuid, text, integer, numeric, text, text, text[]) TO c2c_app;\n"
    + _MORE_UP
)

DOWN = (
    _MORE_DOWN + "DROP FUNCTION c2c.platform_plan_start(uuid, text, integer, numeric, text, text, text[]);\n"
    "CREATE FUNCTION c2c.platform_plan_start(\n"
    "  p_org uuid, p_plan text, p_monthly_cents integer, p_monthly_credits numeric, p_note text, p_key text)\n"
    "RETURNS TABLE (id uuid, applied boolean)\n"
    + _START_BODY.format(features_check="", features="v_plan.features")
    + "REVOKE ALL ON FUNCTION c2c.platform_plan_start(uuid, text, integer, numeric, text, text) FROM PUBLIC;\n"
    "GRANT EXECUTE ON FUNCTION c2c.platform_plan_start(uuid, text, integer, numeric, text, text) TO c2c_app;\n"
    "ALTER TABLE c2c.org_plans DROP CONSTRAINT org_plans_features_known;\n"
)


def _exec(sql: str) -> None:
    from sqlalchemy.util import await_only

    await_only(op.get_bind().connection.dbapi_connection.driver_connection.execute(sql))


def upgrade() -> None:
    _exec(UP)


def downgrade() -> None:
    _exec(DOWN)
