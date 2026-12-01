CREATE TABLE [tutorial_audit].[not_null_stg_dist__depletion_northland_distributor_sku] (
    [distributor_code]       VARCHAR (20)   NULL,
    [report_month]           DATE           NULL,
    [distributor_account_id] VARCHAR (40)   NULL,
    [account_name]           VARCHAR (120)  NULL,
    [city]                   VARCHAR (60)   NULL,
    [state_code]             VARCHAR (2)    NULL,
    [premise_type]           VARCHAR (20)   NULL,
    [distributor_sku]        VARCHAR (40)   NULL,
    [product_description]    VARCHAR (120)  NULL,
    [quantity]               INT            NULL,
    [unit_type]              VARCHAR (10)   NULL,
    [_landed_date]           DATE           NULL,
    [_source_file]           VARCHAR (8000) NULL,
    [_ingested_at]           DATETIME2 (6)  NULL
);


GO