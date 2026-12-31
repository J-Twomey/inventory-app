from datetime import date
from typing import (
    Annotated,
    Any,
    Self,
)

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    field_validator,
    model_validator,
)

from .errors import InvalidFieldsError
from .helper_types import (
    E,
    T,
)
from .item_enums import (
    Category,
    ExpenseSource,
    ExpenseVariant,
    GradingCompany,
    Intent,
    Language,
    ListingType,
    ObjectVariant,
    Qualifier,
    RefundReason,
    RemunerationSource,
    SaleCurrency,
    SellingPlatform,
    Status,
)


def enum_by_name(enum_cls: type[E]) -> BeforeValidator:
    """HTML forms send enum member names, not values, so parse by name."""

    def parse(value: object) -> object:
        if isinstance(value, str):
            try:
                return enum_cls[value.upper()]
            except KeyError:
                raise ValueError(f'Invalid {enum_cls.__name__}: {value}') from None
        return value

    return BeforeValidator(parse)


class ItemBase(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
        from_attributes=True,
    )

    name: str | None = None
    set_name: str | None = None
    category: Annotated[Category | None, enum_by_name(Category)] = None
    language: Annotated[Language | None, enum_by_name(Language)] = None
    qualifiers: list[Annotated[Qualifier, enum_by_name(Qualifier)]] = []
    details: str | None = None
    purchase_date: date | None = None
    purchase_price: int | None = None
    status: Annotated[Status | None, enum_by_name(Status)] = None
    intent: Annotated[Intent | None, enum_by_name(Intent)] = None
    import_fee: int | None = None
    purchase_grading_company: Annotated[
        GradingCompany | None,
        enum_by_name(GradingCompany),
    ] = None
    purchase_grade: float | None = None
    purchase_cert: int | None = None
    list_price: float | None = None
    list_type: Annotated[ListingType | None, enum_by_name(ListingType)] = None
    list_date: date | None = None
    selling_platform: Annotated[SellingPlatform | None, enum_by_name(SellingPlatform)] = None
    sale_total: float | None = None
    sale_date: date | None = None
    shipping: float | None = None
    sale_fee: float | None = None
    jpy_exchange_rate: float | None = None
    group_discount: bool = False
    object_variant: Annotated[ObjectVariant | None, enum_by_name(ObjectVariant)] = None
    audit_target: bool = False
    cracked_from_purchase: bool = False

    @field_validator('*', mode='before')
    @classmethod
    def empty_str_to_none(
        cls,
        v: T,
    ) -> T | None:
        if v == '':
            return None
        return v

    @field_validator('qualifiers', mode='before')
    @classmethod
    def parse_qualifiers(
        cls,
        v: object,
    ) -> object:
        # Runs ahead of the '*' empty_str_to_none, so '' arrives here rather than as None
        if isinstance(v, str):
            return [x.strip() for x in v.split(',') if x.strip()]
        if isinstance(v, list):
            return v
        raise ValueError('Qualifiers must be provided as str or list[Qualifier]')


class ItemCreate(ItemBase):
    name: str
    set_name: str
    category: Annotated[Category, enum_by_name(Category)]
    language: Annotated[Language, enum_by_name(Language)]
    purchase_date: date
    purchase_price: int
    status: Annotated[Status, enum_by_name(Status)]
    intent: Annotated[Intent, enum_by_name(Intent)]
    import_fee: int
    purchase_grading_company: Annotated[GradingCompany, enum_by_name(GradingCompany)]
    list_type: Annotated[ListingType, enum_by_name(ListingType)]
    object_variant: Annotated[ObjectVariant, enum_by_name(ObjectVariant)]

    def to_model_kwargs(self) -> dict[str, Any]:
        return self.model_dump()

    @model_validator(mode='after')
    def check_required_fields_based_on_status(self) -> Self:
        missing = [f for f in self.status.required_fields if getattr(self, f) is None]
        if len(missing) > 0:
            raise InvalidFieldsError(
                f'Status {self.status.name} requires the following missing fields: {missing}',
                missing,
            )
        return self

    @model_validator(mode='after')
    def exchange_rate_matches_sale_currency(self) -> Self:
        if self.jpy_exchange_rate is None or self.selling_platform is None:
            return self
        currency = self.selling_platform.sale_currency
        if currency == SaleCurrency.JPY and self.jpy_exchange_rate != 1:
            raise InvalidFieldsError(
                f'Items sold in JPY must have an exchange rate of 1 '
                f'(got {self.jpy_exchange_rate})',
                ('jpy_exchange_rate', 'selling_platform'),
            )
        if currency == SaleCurrency.USD and self.jpy_exchange_rate == 1:
            raise InvalidFieldsError(
                'Items sold in USD cannot have an exchange rate of 1',
                ('jpy_exchange_rate', 'selling_platform'),
            )
        return self

    @model_validator(mode='after')
    def appropriate_status_based_on_intent(self) -> Self:
        if self.status not in self.intent.allowed_statuses:
            raise InvalidFieldsError(
                f'Item can not have status of {self.status.name} with intent of '
                f'{self.intent.name}',
                ('status', 'intent'),
            )
        return self

    @model_validator(mode='after')
    def list_date_not_before_purchase_date(self) -> Self:
        if (
            self.list_date is not None
            and self.purchase_date is not None
            and self.list_date < self.purchase_date
        ):
            raise InvalidFieldsError(
                f'Listing date cannot be before purchase date '
                f'(got listing date: {self.list_date}, purchase date: {self.purchase_date})',
                ('list_date', 'purchase_date'),
            )
        return self

    @model_validator(mode='after')
    def sale_date_not_before_list_date(self) -> Self:
        if (
            self.list_date is not None
            and self.sale_date is not None
            and self.sale_date < self.list_date
        ):
            raise InvalidFieldsError(
                f'Sale date cannot be before listing date '
                f'(got sale date: {self.sale_date}, listing date: {self.list_date})',
                ('sale_date', 'list_date'),
            )
        return self

    @model_validator(mode='after')
    def check_required_null_fields_based_on_status(self) -> Self:
        not_null = [f for f in self.status.required_to_be_null if getattr(self, f) is not None]
        if len(not_null) > 0:
            raise InvalidFieldsError(
                f'Status {self.status.name} requires the following fields to be null: {not_null}',
                not_null,
            )
        return self

    @model_validator(mode='after')
    def appropriate_listing_type(self) -> Self:
        if self.list_type == ListingType.NO_LIST:
            if self.status in (Status.LISTED, Status.CLOSED):
                raise InvalidFieldsError(
                    'Item cannot have list_type of NO_LIST if listed or sold',
                    ('list_type', 'status'),
                )
        elif self.status not in (Status.LISTED, Status.CLOSED):
            raise InvalidFieldsError(
                'Item cannot have a list_type other than NO_LIST if not listed or sold',
                ('list_type', 'status'),
            )
        return self

    @model_validator(mode='after')
    def purchase_grading_fields_all_set_or_all_null(self) -> Self:
        is_set = [
            self.purchase_grading_company != GradingCompany.RAW,
            self.purchase_grade is not None,
            self.purchase_cert is not None,
        ]
        if any(is_set) and not all(is_set):
            raise InvalidFieldsError(
                'Purchase grading company, grade, and cert must all be set, or all be none '
                '(grading company RAW)',
                ('purchase_grading_company', 'purchase_grade', 'purchase_cert'),
            )
        return self

    @model_validator(mode='after')
    def appropriate_group_discount(self) -> Self:
        if self.group_discount and self.status != Status.CLOSED:
            raise InvalidFieldsError(
                'Group discount cannot be assigned to an unsold item',
                ('group_discount', 'status'),
            )
        return self


class ItemUpdate(ItemBase):
    def to_model_kwargs(self) -> dict[str, Any]:
        return self.model_dump(exclude_unset=True)


class SearchBase(BaseModel):
    model_config = ConfigDict(extra='forbid')

    name: str | None = None
    set_name: str | None = None
    category: Annotated[Category | None, enum_by_name(Category)] = None
    language: Annotated[Language | None, enum_by_name(Language)] = None
    qualifiers: list[Annotated[Qualifier, enum_by_name(Qualifier)]] = []
    no_qualifiers: bool | None = None
    details: str | None = None

    @model_validator(mode='before')
    @classmethod
    def treat_empty_fields_as_unset(cls, data: object) -> object:
        if isinstance(data, dict):
            return {k: v for k, v in data.items() if v is not None and v != ''}
        return data

    @model_validator(mode='after')
    def check_no_qualifiers_not_combined_with_qualifiers(self) -> Self:
        if self.no_qualifiers and self.qualifiers:
            raise ValueError('Cannot search for items with no qualifiers and specific qualifiers')
        return self


class ItemSearch(SearchBase):
    purchase_date_min: date | None = None
    purchase_date_max: date | None = None
    purchase_price_min: int | None = None
    purchase_price_max: int | None = None
    status: Annotated[Status | None, enum_by_name(Status)] = None
    intent: Annotated[Intent | None, enum_by_name(Intent)] = None
    purchase_grading_company: Annotated[
        GradingCompany | None,
        enum_by_name(GradingCompany),
    ] = None
    purchase_grade: float | None = None
    cracked_from_purchase: bool | None = None
    grading_company: Annotated[GradingCompany | None, enum_by_name(GradingCompany)] = None
    grade_min: float | None = None
    grade_max: float | None = None
    cert_min: int | None = None
    cert_max: int | None = None
    in_submission: int | None = None
    num_submissions_min: int | None = None
    num_submissions_max: int | None = None
    cracked_from_submission: bool | None = None
    total_grading_fees_min: int | None = None
    total_grading_fees_max: int | None = None
    list_type: Annotated[ListingType | None, enum_by_name(ListingType)] = None
    list_date_min: date | None = None
    list_date_max: date | None = None
    selling_platform: Annotated[SellingPlatform | None, enum_by_name(SellingPlatform)] = None
    sale_total_min: float | None = None
    sale_total_max: float | None = None
    sale_date_min: date | None = None
    sale_date_max: date | None = None
    group_discount: bool | None = None
    object_variant: Annotated[ObjectVariant | None, enum_by_name(ObjectVariant)] = None
    audit_target: bool | None = None
    total_cost_min: int | None = None
    total_cost_max: int | None = None
    return_jpy_min: int | None = None
    return_jpy_max: int | None = None
    net_jpy_min: int | None = None
    net_jpy_max: int | None = None
    net_percent_min: float | None = None
    net_percent_max: float | None = None


class GradingRecordSearch(SearchBase):
    item_id: int | None = None
    submission_number: int | None = None
    submission_company: Annotated[GradingCompany | None, enum_by_name(GradingCompany)] = None
    submission_date_min: date | None = None
    submission_date_max: date | None = None
    return_date_min: date | None = None
    return_date_max: date | None = None
    grade_min: float | None = None
    grade_max: float | None = None
    cert_min: int | None = None
    cert_max: int | None = None
    is_cracked: bool | None = None
    card_cost_min: int | None = None
    card_cost_max: int | None = None
    grading_fee_min: int | None = None
    grading_fee_max: int | None = None
    total_cost_min: int | None = None
    total_cost_max: int | None = None
    return_jpy_min: int | None = None
    return_jpy_max: int | None = None
    net_jpy_min: int | None = None
    net_jpy_max: int | None = None


class ItemForSubmissionForm(BaseModel):
    """
    This is necessary for usage with javascript to provide nicely formatted strings that can be
    used as is in the display. If further information about an item is required it can be added
    here.
    """

    model_config = ConfigDict(
        extra='forbid',
        from_attributes=True,
    )

    name: str
    set_name: str
    category: str
    language: str
    intent: str
    purchase_date: date
    purchase_price: int
    status: str
    qualifiers: list[str]
    details: str | None


class SubmissionBase(BaseModel):
    model_config = ConfigDict(extra='forbid')

    submission_number: int | None = None
    submission_company: GradingCompany | None = None
    submission_date: date | None = None
    return_date: date | None = None
    break_even_date: date | None = None

    @model_validator(mode='after')
    def return_date_not_before_submission_date(self) -> Self:
        if (
            self.submission_date is not None
            and self.return_date is not None
            and self.return_date < self.submission_date
        ):
            raise ValueError(
                f'Return date cannot be before submission date '
                f'(got return date: {self.return_date}, '
                f'submission date: {self.submission_date})',
            )
        return self

    @model_validator(mode='after')
    def break_even_date_not_before_return_date(self) -> Self:
        if (
            self.return_date is not None
            and self.break_even_date is not None
            and self.break_even_date < self.return_date
        ):
            raise ValueError(
                f'Break even date cannot be before return date '
                f'(got break even date: {self.break_even_date}, '
                f'return date: {self.return_date})',
            )
        return self


class SubmissionCreate(SubmissionBase):
    submission_number: int
    submission_company: GradingCompany

    def to_model_kwargs(self) -> dict[str, int | date | None]:
        return self.model_dump()


class GradingRecordBase(BaseModel):
    model_config = ConfigDict(extra='forbid')

    item_id: int | None = None
    submission_id: int | None = None
    grading_fee: int | None = None
    grade: float | None = None
    cert: int | None = None
    is_cracked: bool = False

    @field_validator('*', mode='before')
    @classmethod
    def empty_str_to_none(
        cls,
        v: T,
    ) -> T | None:
        if v == '':
            return None
        return v


class GradingRecordCreate(GradingRecordBase):
    item_id: int
    submission_id: int

    def to_model_kwargs(self) -> dict[str, int | float | bool | None]:
        return self.model_dump()


class GradingRecordUpdate(GradingRecordBase):
    def to_model_kwargs(self) -> dict[str, Any]:
        return self.model_dump(exclude_unset=True)


class RefundBase(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
        from_attributes=True,
    )

    item_id: int | None = None
    refund_amount_usd: float | None = None
    refund_date: date | None = None
    refund_reason: Annotated[RefundReason | None, enum_by_name(RefundReason)] = None
    usd_to_jpy_rate: float | None = None

    @field_validator('*', mode='before')
    @classmethod
    def empty_str_to_none(
        cls,
        v: T,
    ) -> T | None:
        if v == '':
            return None
        return v


class RefundCreate(RefundBase):
    refund_amount_usd: float
    refund_date: date
    refund_reason: Annotated[RefundReason, enum_by_name(RefundReason)]
    usd_to_jpy_rate: float

    def to_model_kwargs(self) -> dict[str, Any]:
        return self.model_dump()


class RefundUpdate(RefundBase):
    def to_model_kwargs(self) -> dict[str, Any]:
        return self.model_dump(exclude_unset=True)


class RemunerationBase(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
        from_attributes=True,
    )

    item_id: int | None = None
    remuneration_amount_jpy: int | None = None
    remuneration_date: date | None = None
    remuneration_source: Annotated[
        RemunerationSource | None,
        enum_by_name(RemunerationSource),
    ] = None

    @field_validator('*', mode='before')
    @classmethod
    def empty_str_to_none(
        cls,
        v: T,
    ) -> T | None:
        if v == '':
            return None
        return v


class RemunerationCreate(RemunerationBase):
    remuneration_amount_jpy: int
    remuneration_date: date
    remuneration_source: Annotated[RemunerationSource, enum_by_name(RemunerationSource)]

    def to_model_kwargs(self) -> dict[str, Any]:
        return self.model_dump()


class RemunerationUpdate(RemunerationBase):
    def to_model_kwargs(self) -> dict[str, Any]:
        return self.model_dump(exclude_unset=True)


class ExpenseBase(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
        from_attributes=True,
    )

    order_item: str | None = None
    order_type: Annotated[ExpenseVariant | None, enum_by_name(ExpenseVariant)] = None
    volume: int | None = None
    cost_jpy: int | None = None
    expense_date: date | None = None
    expense_location: Annotated[ExpenseSource | None, enum_by_name(ExpenseSource)] = None

    @field_validator('*', mode='before')
    @classmethod
    def empty_str_to_none(
        cls,
        v: T,
    ) -> T | None:
        if v == '':
            return None
        return v


class ExpenseCreate(ExpenseBase):
    order_item: str
    order_type: Annotated[ExpenseVariant, enum_by_name(ExpenseVariant)]
    volume: int
    cost_jpy: int
    expense_date: date
    expense_location: Annotated[ExpenseSource, enum_by_name(ExpenseSource)]

    def to_model_kwargs(self) -> dict[str, Any]:
        return self.model_dump()


class ExpenseUpdate(ExpenseBase):
    def to_model_kwargs(self) -> dict[str, Any]:
        return self.model_dump(exclude_unset=True)
