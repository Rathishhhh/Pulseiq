SELECT entry_id AS record_id, count(*)::BIGINT AS affected_rows,
       sum(debit) AS debits, sum(credit) AS credits, sum(debit-credit) AS difference
FROM i_fact_ledger GROUP BY entry_id HAVING abs(sum(debit-credit))>0.005
