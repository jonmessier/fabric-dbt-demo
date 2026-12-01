CREATE TABLE [audit].[not_null_dim_date_date_key] (
    [date_key]                 INT          NULL,
    [calendar_date]            DATE         NULL,
    [calendar_year]            INT          NULL,
    [calendar_quarter]         INT          NULL,
    [calendar_month]           INT          NULL,
    [month_name]               VARCHAR (10) NULL,
    [month_start_date]         DATE         NULL,
    [day_of_week]              INT          NULL,
    [day_name]                 VARCHAR (10) NULL,
    [is_weekend]               BIT          NULL,
    [fiscal_year]              INT          NULL,
    [fiscal_quarter]           INT          NULL,
    [fiscal_period]            INT          NULL,
    [fiscal_period_name]       VARCHAR (12) NULL,
    [fiscal_period_start_date] DATE         NULL,
    [fiscal_period_end_date]   DATE         NULL
);


GO