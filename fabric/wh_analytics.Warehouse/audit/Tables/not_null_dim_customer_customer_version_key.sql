CREATE TABLE [audit].[not_null_dim_customer_customer_version_key] (
    [customer_version_key] VARCHAR (64)  NULL,
    [customer_no]          VARCHAR (20)  NULL,
    [customer_name]        VARCHAR (120) NULL,
    [customer_type]        VARCHAR (20)  NULL,
    [channel]              VARCHAR (40)  NULL,
    [city]                 VARCHAR (60)  NULL,
    [state_code]           VARCHAR (2)   NULL,
    [sales_region]         VARCHAR (40)  NULL,
    [price_tier]           VARCHAR (5)   NULL,
    [territory]            VARCHAR (30)  NULL,
    [salesperson]          VARCHAR (60)  NULL,
    [valid_from]           DATETIME2 (6) NULL,
    [valid_to]             DATETIME2 (6) NULL,
    [is_current]           BIT           NULL
);


GO