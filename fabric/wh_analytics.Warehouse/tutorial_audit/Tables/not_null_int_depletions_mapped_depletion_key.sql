CREATE TABLE [tutorial_audit].[not_null_int_depletions_mapped_depletion_key] (
    [depletion_key]          VARCHAR (160)   NULL,
    [distributor_code]       VARCHAR (20)    NULL,
    [report_month]           DATE            NULL,
    [distributor_account_id] VARCHAR (40)    NULL,
    [account_name]           VARCHAR (120)   NULL,
    [premise_type]           VARCHAR (20)    NULL,
    [city]                   VARCHAR (60)    NULL,
    [state_code]             VARCHAR (2)     NULL,
    [distributor_sku]        VARCHAR (40)    NULL,
    [product_description]    VARCHAR (120)   NULL,
    [item_no]                VARCHAR (20)    NULL,
    [brand_code]             VARCHAR (10)    NULL,
    [package_code]           VARCHAR (20)    NULL,
    [is_sku_mapped]          BIT             NULL,
    [quantity]               INT             NULL,
    [unit_type]              VARCHAR (10)    NULL,
    [barrels]                DECIMAL (18, 4) NULL,
    [case_equivalents]       DECIMAL (18, 4) NULL,
    [_source_file]           VARCHAR (8000)  NULL,
    [_ingested_at]           DATETIME2 (6)   NULL
);


GO