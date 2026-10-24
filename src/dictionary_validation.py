"""Official dictionary scalar coverage; never invent missing business contracts."""

from .validation import parse_value


def supplement(table, source, validation, contracts, dictionary):
    fields={r['column']:r['data_type'] for r in dictionary if r['sheet']==table}
    if not fields:
        return {'basis':'NO_DICTIONARY_SCHEMA','columns':[]}
    missing=sorted(set(fields)-set(source.frame.columns))
    for name in missing:
        reason=f'DICTIONARY_MISSING_COLUMN: {name}'
        validation.schema_errors.append(reason)
        for reasons in validation.reasons:
            reasons.append(reason)
    contracted={c.name for c in contracts}
    for name,kind in fields.items():
        if name not in source.frame or name in contracted:
            continue
        for i,value in enumerate(source.frame[name]):
            try:
                parse_value(value,kind)
            except (ValueError,ArithmeticError,OverflowError):
                validation.reasons[i].append(f'DICTIONARY_TYPE: {name}: expected {kind}')
    return {'basis':'OFFICIAL_DICTIONARY_TYPES_ONLY', 'columns':sorted(set(fields)&set(source.frame)),
            'contract_columns':sorted(contracted),'missing':missing,
            'nullable_and_business_rules':'Only where an official data contract supplies them'}
