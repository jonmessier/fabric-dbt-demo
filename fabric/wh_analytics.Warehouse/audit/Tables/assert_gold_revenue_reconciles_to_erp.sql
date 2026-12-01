CREATE TABLE [audit].[assert_gold_revenue_reconciles_to_erp] (
    [erp_net_amount]  DECIMAL (38, 2) NULL,
    [gold_net_amount] DECIMAL (38, 2) NULL,
    [difference]      DECIMAL (38, 2) NULL
);


GO