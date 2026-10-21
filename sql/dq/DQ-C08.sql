SELECT expense_id AS record_id,1::BIGINT AS affected_rows,
       total_amount,amount_excl_gst,gst_amount,
       total_amount-amount_excl_gst-gst_amount AS difference
FROM i_fact_expense WHERE abs(total_amount-amount_excl_gst-gst_amount)>0.01
