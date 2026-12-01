CREATE TABLE [tutorial_audit].[not_null_fct_channel_inventory_monthly_channel_inventory_key] (
    [channel_inventory_key]    VARCHAR (60)    NULL,
    [month_date_key]           INT             NULL,
    [report_month]             DATE            NULL,
    [distributor_code]         VARCHAR (20)    NULL,
    [brand_code]               VARCHAR (10)    NULL,
    [shipped_barrels]          DECIMAL (18, 4) NULL,
    [depleted_barrels]         DECIMAL (18, 4) NULL,
    [net_change_barrels]       DECIMAL (18, 4) NULL,
    [ending_inventory_barrels] DECIMAL (18, 4) NULL,
    [weeks_of_supply]          DECIMAL (9, 2)  NULL
);


GO