-- These are filtered candidate groups BEFORE release. The reporting boundary
-- withholds them; detecting a suppressed candidate is not a privacy breach.
SELECT metric_id || ':' || group_key AS record_id,1::BIGINT AS affected_rows,
       metric_id,group_size,minimum_group_size,count_unit
FROM i_privacy_groups WHERE group_size<minimum_group_size
