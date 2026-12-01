CREATE TABLE [tutorial_audit].[not_null_fct_depletion_depletion_key] (
    [depletion_key]      VARCHAR (160)   NULL,
    [month_date_key]     INT             NULL,
    [report_month]       DATE            NULL,
    [distributor_code]   VARCHAR (20)    NULL,
    [retail_account_key] VARCHAR (64)    NULL,
    [product_key]        VARCHAR (40)    NULL,
    [brand_code]         VARCHAR (10)    NULL,
    [distributor_sku]    VARCHAR (40)    NULL,
    [is_sku_mapped]      BIT             NULL,
    [quantity]           INT             NULL,
    [unit_type]          VARCHAR (10)    NULL,
    [barrels]            DECIMAL (18, 4) NULL,
    [case_equivalents]   DECIMAL (18, 4) NULL
);


GO