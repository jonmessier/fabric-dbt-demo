CREATE TABLE [audit].[not_null_fct_excise_tax_monthly_rate_per_barrel] (
    [excise_key]        VARCHAR (20)    NULL,
    [month_date_key]    INT             NULL,
    [sales_month]       DATE            NULL,
    [state_code]        VARCHAR (2)     NULL,
    [net_barrels]       DECIMAL (18, 4) NULL,
    [rate_per_barrel]   DECIMAL (9, 4)  NULL,
    [excise_tax_amount] DECIMAL (18, 2) NULL
);


GO