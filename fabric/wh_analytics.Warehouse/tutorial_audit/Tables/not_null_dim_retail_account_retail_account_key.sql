CREATE TABLE [tutorial_audit].[not_null_dim_retail_account_retail_account_key] (
    [retail_account_key]     VARCHAR (64)  NULL,
    [distributor_code]       VARCHAR (20)  NULL,
    [distributor_account_id] VARCHAR (40)  NULL,
    [account_name]           VARCHAR (120) NULL,
    [premise_type]           VARCHAR (20)  NULL,
    [city]                   VARCHAR (60)  NULL,
    [state_code]             VARCHAR (2)   NULL
);


GO