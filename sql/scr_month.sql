-- One month of SCR.data (Banco Central do Brasil, version 2): household (PF) credit by product group.
-- {path} is replaced by the month's CSV. Amounts use a decimal comma; every field is quoted.
CREATE OR REPLACE TEMP VIEW scr AS
SELECT
    data_base,
    uf,
    segmento,
    porte,
    CASE
        WHEN submodalidade ILIKE '%cartão de crédito%' THEN 'card'
        WHEN submodalidade ILIKE '%sem consignação%' THEN 'personal_non_payroll'
        WHEN submodalidade ILIKE '%com consignação%' THEN 'payroll'
        WHEN submodalidade ILIKE '%veículos automotores%' THEN 'vehicles'
        WHEN modalidade ILIKE 'Financiamentos imobiliários%' THEN 'housing'
        WHEN submodalidade ILIKE 'Cheque especial%' THEN 'overdraft'
        WHEN modalidade ILIKE 'Financiamentos rurais%' THEN 'rural'
        ELSE 'other'
    END AS product,
    carteira_ativa,
    vencido_de_15_ate_90_dias,
    vencido_acima_de_90_dias,
    carteira_inadimplencia,
    ativo_problematico
FROM read_csv('{path}', delim = ';', quote = '"', header = true, decimal_separator = ',',
              types = {'carteira_ativa': 'DOUBLE', 'vencido_de_15_ate_90_dias': 'DOUBLE',
                       'vencido_acima_de_90_dias': 'DOUBLE', 'carteira_inadimplencia': 'DOUBLE',
                       'ativo_problematico': 'DOUBLE', 'data_base': 'VARCHAR'})
WHERE cliente = 'PF';
