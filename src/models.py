from datetime import date

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    Float,
    ForeignKey,
    Integer,
    String,
    case,
    cast,
    func,
    literal,
    null,
    or_,
    select,
    true,
)
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy.orm import (
    Mapped,
    mapped_column,
    relationship,
)
from sqlalchemy.sql.elements import ColumnElement

from .database import Base
from .item_enums import (
    Category,
    EnumInt,
    EnumList,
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
    Route,
    SaleCurrency,
    SellingPlatform,
    Status,
)

NullableDate = Mapped[date | None]
NullableFloat = Mapped[float | None]
NullableInt = Mapped[int | None]


def NullableDateColumn() -> NullableDate:  # noqa: N802
    return mapped_column(Date, nullable=True)


def NullableFloatColumn() -> NullableFloat:  # noqa: N802
    return mapped_column(Float, nullable=True)


def NullableIntColumn() -> NullableInt:  # noqa: N802
    return mapped_column(Integer, nullable=True)


class Item(Base):
    __tablename__ = 'items'

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String)
    set_name: Mapped[str] = mapped_column(String)
    category: Mapped[Category] = mapped_column(EnumInt(Category), nullable=False)
    language: Mapped[Language] = mapped_column(EnumInt(Language), nullable=False)
    qualifiers: Mapped[list[Qualifier]] = mapped_column(EnumList(Qualifier), default=list)
    details: Mapped[str | None] = mapped_column(String, nullable=True)
    purchase_date: Mapped[date] = mapped_column(Date)
    purchase_price: Mapped[int] = mapped_column(Integer)
    status: Mapped[Status] = mapped_column(EnumInt(Status), nullable=False)
    intent: Mapped[Intent] = mapped_column(EnumInt(Intent), nullable=False)
    import_fee: Mapped[int] = mapped_column(Integer)
    purchase_grading_company: Mapped[GradingCompany] = mapped_column(
        EnumInt(GradingCompany),
        nullable=False,
    )
    purchase_cert: NullableInt = NullableIntColumn()
    purchase_grade: NullableFloat = NullableFloatColumn()
    list_price: NullableFloat = NullableFloatColumn()
    list_type: Mapped[ListingType] = mapped_column(EnumInt(ListingType), nullable=False)
    list_date: NullableDate = NullableDateColumn()
    selling_platform: Mapped[SellingPlatform | None] = mapped_column(
        EnumInt(SellingPlatform),
        nullable=True,
    )
    sale_total: NullableFloat = NullableFloatColumn()
    sale_date: NullableDate = NullableDateColumn()
    shipping: NullableFloat = NullableFloatColumn()
    sale_fee: NullableFloat = NullableFloatColumn()
    jpy_exchange_rate: NullableFloat = NullableFloatColumn()
    group_discount: Mapped[bool] = mapped_column(Boolean)
    object_variant: Mapped[ObjectVariant] = mapped_column(EnumInt(ObjectVariant), nullable=False)
    audit_target: Mapped[bool] = mapped_column(Boolean)
    cracked_from_purchase: Mapped[bool] = mapped_column(Boolean)

    submissions: Mapped[list['GradingRecord']] = relationship(
        back_populates='original_item',
        cascade='all, delete-orphan',
        passive_deletes=True,
    )

    @hybrid_property
    def total_grading_fees(self) -> int:
        return sum(sub.grading_fee for sub in self.submissions if sub.grading_fee is not None)

    @total_grading_fees.inplace.expression
    @classmethod
    def _total_grading_fees_expression(cls) -> ColumnElement[int]:
        return (
            select(func.coalesce(func.sum(GradingRecord.grading_fee), 0))
            .where(GradingRecord.item_id == cls.id)
            .correlate(cls)
            .scalar_subquery()
        )

    @hybrid_property
    def num_submissions(self) -> int:
        return len(self.submissions)

    @num_submissions.inplace.expression
    @classmethod
    def _num_submissions_expression(cls) -> ColumnElement[int]:
        return (
            select(func.count())
            .select_from(GradingRecord)
            .where(GradingRecord.item_id == cls.id)
            .correlate(cls)
            .scalar_subquery()
        )

    @hybrid_property
    def cracked_from_submission(self) -> bool:
        return any(record.is_cracked for record in self.submissions)

    @cracked_from_submission.inplace.expression
    @classmethod
    def _cracked_from_submission_expression(cls) -> ColumnElement[bool]:
        return (
            select(GradingRecord.id)
            .where(GradingRecord.item_id == cls.id, GradingRecord.is_cracked.is_(true()))
            .correlate(cls)
            .exists()
        )

    @hybrid_property
    def purchase_price_for_totals(self) -> int:
        if self.object_variant == ObjectVariant.FROM_GROUP:
            return 0
        return self.purchase_price

    @purchase_price_for_totals.inplace.expression
    @classmethod
    def _purchase_price_for_totals_expression(cls) -> ColumnElement[int]:
        return case(
            (cls.object_variant == ObjectVariant.FROM_GROUP, 0),
            else_=cls.purchase_price,
        )

    @hybrid_property
    def total_cost(self) -> int:
        return self.purchase_price + self.total_grading_fees + self.import_fee

    @total_cost.inplace.expression
    @classmethod
    def _total_cost_expression(cls) -> ColumnElement[int]:
        return cls.purchase_price + cls.total_grading_fees + cls.import_fee

    @hybrid_property
    def total_cost_for_totals(self) -> int:
        return self.purchase_price_for_totals + self.total_grading_fees + self.import_fee

    @total_cost_for_totals.inplace.expression
    @classmethod
    def _total_cost_for_totals_expression(cls) -> ColumnElement[int]:
        return cls.purchase_price_for_totals + cls.total_grading_fees + cls.import_fee

    @hybrid_property
    def grading_company(self) -> GradingCompany:
        latest_submission = max(
            self.submissions,
            key=lambda s: s.submission_number,
            default=None,
        )
        if latest_submission is None:
            if self.cracked_from_purchase:
                return GradingCompany.RAW
            return self.purchase_grading_company
        if latest_submission.is_cracked or latest_submission.grade is None:
            return GradingCompany.RAW
        return latest_submission.submission.submission_company

    @grading_company.inplace.expression
    @classmethod
    def _grading_company_expression(cls) -> ColumnElement[GradingCompany]:
        latest_company = (
            select(GradingRecord.submission_company)
            .where(GradingRecord.item_id == cls.id)
            .order_by(GradingRecord.submission_number.desc())
            .limit(1)
            .scalar_subquery()
        )
        latest_cracked = (
            select(GradingRecord.is_cracked)
            .where(GradingRecord.item_id == cls.id)
            .order_by(GradingRecord.submission_number.desc())
            .limit(1)
            .scalar_subquery()
        )
        latest_grade = (
            select(GradingRecord.grade)
            .where(GradingRecord.item_id == cls.id)
            .order_by(GradingRecord.submission_number.desc())
            .limit(1)
            .scalar_subquery()
        )
        return case(
            (
                latest_company.is_(None),
                case(
                    (
                        cls.cracked_from_purchase.is_(true()),
                        literal(GradingCompany.RAW, type_=cls.purchase_grading_company.type),
                    ),
                    else_=cls.purchase_grading_company,
                ),
            ),
            else_=case(
                (
                    or_(latest_cracked.is_(true()), latest_grade.is_(None)),
                    literal(GradingCompany.RAW, type_=cls.purchase_grading_company.type),
                ),
                else_=latest_company,
            ),
        )

    @hybrid_property
    def grade(self) -> float | None:
        latest_submission = max(
            self.submissions,
            key=lambda s: s.submission_number,
            default=None,
        )
        if latest_submission is None:
            if self.cracked_from_purchase:
                return None
            return self.purchase_grade
        if latest_submission.is_cracked:
            return None
        return latest_submission.grade

    @grade.inplace.expression
    @classmethod
    def _grade_expression(cls) -> ColumnElement[float | None]:
        latest_grade = (
            select(GradingRecord.grade)
            .where(GradingRecord.item_id == cls.id)
            .order_by(GradingRecord.submission_number.desc())
            .limit(1)
            .scalar_subquery()
        )
        latest_cracked = (
            select(GradingRecord.is_cracked)
            .where(GradingRecord.item_id == cls.id)
            .order_by(GradingRecord.submission_number.desc())
            .limit(1)
            .scalar_subquery()
        )
        return case(
            (
                latest_cracked.is_(None),
                case(
                    (cls.cracked_from_purchase.is_(true()), literal(None, type_=Float())),
                    else_=cls.purchase_grade,
                ),
            ),
            else_=case(
                (latest_cracked.is_(true()), literal(None, type_=Float())),
                else_=latest_grade,
            ),
        )

    @hybrid_property
    def cert(self) -> int | None:
        latest_submission = max(
            self.submissions,
            key=lambda s: s.submission_number,
            default=None,
        )
        if latest_submission is None:
            if self.cracked_from_purchase:
                return None
            return self.purchase_cert
        if latest_submission.is_cracked:
            return None
        return latest_submission.cert

    @cert.inplace.expression
    @classmethod
    def _cert_expression(cls) -> ColumnElement[int | None]:
        latest_cert = (
            select(GradingRecord.cert)
            .where(GradingRecord.item_id == cls.id)
            .order_by(GradingRecord.submission_number.desc())
            .limit(1)
            .scalar_subquery()
        )
        latest_cracked = (
            select(GradingRecord.is_cracked)
            .where(GradingRecord.item_id == cls.id)
            .order_by(GradingRecord.submission_number.desc())
            .limit(1)
            .scalar_subquery()
        )
        return case(
            (
                # is_cracked is non-nullable, so a NULL here means no grading records exist;
                # latest_cert can be NULL for a pending record and must not trigger the fallback
                latest_cracked.is_(None),
                case(
                    (cls.cracked_from_purchase.is_(true()), literal(None, type_=Integer())),
                    else_=cls.purchase_cert,
                ),
            ),
            else_=case(
                (latest_cracked.is_(true()), literal(None, type_=Integer())),
                else_=latest_cert,
            ),
        )

    @hybrid_property
    def route(self) -> Route:
        is_keep = self.intent == Intent.KEEP
        if self.purchase_grade is not None:
            return Route.GRADED_KEEP if is_keep else Route.GRADED_SELL
        if self.submissions or self.intent == Intent.GRADE:
            return Route.SUBMIT_KEEP if is_keep else Route.SUBMIT_SELL
        return Route.RAW_KEEP if is_keep else Route.RAW_SELL

    @route.inplace.expression
    @classmethod
    def _route_expression(cls) -> ColumnElement[Route]:
        has_grading_records = (
            select(GradingRecord.id).where(GradingRecord.item_id == cls.id).correlate(cls).exists()
        )

        def keep_or_not(keep: Route, not_keep: Route) -> ColumnElement[Route]:
            return case(
                (cls.intent == Intent.KEEP, literal(keep, type_=EnumInt(Route))),
                else_=literal(not_keep, type_=EnumInt(Route)),
            )

        return case(
            (cls.purchase_grade.is_not(None), keep_or_not(Route.GRADED_KEEP, Route.GRADED_SELL)),
            (
                or_(has_grading_records, cls.intent == Intent.GRADE),
                keep_or_not(Route.SUBMIT_KEEP, Route.SUBMIT_SELL),
            ),
            else_=keep_or_not(Route.RAW_KEEP, Route.RAW_SELL),
        )

    @hybrid_property
    def total_fees(self) -> float | None:
        if self.shipping is None or self.sale_fee is None:
            return None
        return round(self.shipping + self.sale_fee, 2)

    @total_fees.inplace.expression
    @classmethod
    def _total_fees_expression(cls) -> ColumnElement[float | None]:
        return case(
            (
                (cls.shipping.is_not(None)) & (cls.sale_fee.is_not(None)),
                func.round(cls.shipping + cls.sale_fee, 2),
            ),
            else_=null(),
        )

    @property
    def sale_currency(self) -> SaleCurrency | None:
        if self.selling_platform is None:
            return None
        return self.selling_platform.sale_currency

    @hybrid_property
    def sale_return(self) -> float | None:
        if self.sale_total is None or self.total_fees is None:
            return None
        return round(self.sale_total - self.total_fees, 2)

    @sale_return.inplace.expression
    @classmethod
    def _sale_return_expression(cls) -> ColumnElement[float | None]:
        return case(
            (
                (cls.sale_total.is_not(None)) & (cls.total_fees.is_not(None)),
                func.round(cls.sale_total - cls.total_fees, 2),
            ),
            else_=null(),
        )

    @hybrid_property
    def return_jpy(self) -> int | None:
        if self.sale_return is None or self.jpy_exchange_rate is None:
            return None
        return round(self.sale_return * self.jpy_exchange_rate)

    @return_jpy.inplace.expression
    @classmethod
    def _return_jpy_expression(cls) -> ColumnElement[int | None]:
        return case(
            (
                (cls.sale_return.is_not(None)) & (cls.jpy_exchange_rate.is_not(None)),
                cast(func.round(cls.sale_return * cls.jpy_exchange_rate, 0), Integer),
            ),
            else_=null(),
        )

    @hybrid_property
    def net_jpy(self) -> int | None:
        if self.return_jpy is None:
            return None
        return round(self.return_jpy - self.total_cost)

    @net_jpy.inplace.expression
    @classmethod
    def _net_jpy_expression(cls) -> ColumnElement[int | None]:
        return case(
            (
                cls.return_jpy.is_not(None),
                cast(func.round(cls.return_jpy - cls.total_cost, 0), Integer),
            ),
            else_=null(),
        )

    @hybrid_property
    def net_percent(self) -> float | None:
        if self.net_jpy is None:
            return None
        if self.total_cost == 0:
            return 0.0
        return round(100 * self.net_jpy / self.total_cost, 2)

    @net_percent.inplace.expression
    @classmethod
    def _net_percent_expression(cls) -> ColumnElement[float | None]:
        return case(
            (
                cls.net_jpy.is_(None),
                null(),
            ),
            (
                cls.total_cost != 0,
                func.round(100 * cls.net_jpy / cls.total_cost, 2),
            ),
            else_=0.0,
        )


class Submission(Base):
    __tablename__ = 'submissions'

    id: Mapped[int] = mapped_column(primary_key=True)
    submission_number: Mapped[int] = mapped_column(Integer, unique=True, nullable=False)
    submission_company: Mapped[GradingCompany] = mapped_column(
        EnumInt(GradingCompany),
        nullable=False,
    )
    submission_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    return_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    break_even_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    submission_items: Mapped[list['GradingRecord']] = relationship(
        back_populates='submission',
        cascade='all, delete-orphan',
    )

    __table_args__ = (
        CheckConstraint(
            'submission_number >= 0',
            name='ck_submission_number_non_negative',
        ),
    )

    @hybrid_property
    def card_cost(self) -> int:
        return sum(record.card_cost for record in self.submission_items)

    @hybrid_property
    def grading_cost(self) -> int:
        grading_fees = [item.grading_fee or 0 for item in self.submission_items]
        return sum(grading_fees)

    @hybrid_property
    def total_cost(self) -> int:
        return self.card_cost + self.grading_cost

    @hybrid_property
    def total_return(self) -> int:
        return sum(
            record.return_jpy for record in self.submission_items if record.return_jpy is not None
        )

    @hybrid_property
    def total_profit(self) -> int:
        return self.total_return - self.total_cost

    @hybrid_property
    def profit_on_sold(self) -> int:
        return sum(
            record.return_jpy - record.card_cost - (record.grading_fee or 0)
            for record in self.submission_items
            if record.return_jpy is not None
        )

    @hybrid_property
    def num_cards(self) -> int:
        return len(self.submission_items)

    @hybrid_property
    def num_sold(self) -> int:
        return len([record for record in self.submission_items if record.return_jpy is not None])

    @hybrid_property
    def percent_sold(self) -> float:
        return round(100 * self.num_sold / self.num_cards, 2)

    @hybrid_property
    def profit_per_sold(self) -> int:
        if self.num_sold == 0:
            return 0
        return round(self.profit_on_sold / self.num_sold)

    @hybrid_property
    def num_closed(self) -> int:
        return len(
            [
                record
                for record in self.submission_items
                if record.return_jpy is not None or record.is_cracked
            ],
        )

    @hybrid_property
    def percent_closed(self) -> float:
        return round(100 * self.num_closed / self.num_cards, 2)

    @hybrid_property
    def profit_per_closed(self) -> int:
        if self.num_closed == 0:
            return 0
        return round(self.profit_on_sold / self.num_closed)


class GradingRecord(Base):
    __tablename__ = 'grading_records'

    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(
        ForeignKey('items.id', ondelete='CASCADE'),
        index=True,
        nullable=False,
    )
    submission_id: Mapped[int] = mapped_column(
        ForeignKey('submissions.id', ondelete='CASCADE'),
        nullable=False,
    )
    grading_fee: NullableInt = NullableIntColumn()
    grade: NullableFloat = NullableFloatColumn()
    cert: NullableInt = NullableIntColumn()
    is_cracked: Mapped[bool] = mapped_column(Boolean)

    submission: Mapped[Submission] = relationship(back_populates='submission_items')
    original_item: Mapped[Item] = relationship(back_populates='submissions')

    @hybrid_property
    def card_cost(self) -> int:
        if self.is_cracked:
            return 0
        return self.original_item.purchase_price + self.original_item.import_fee

    @card_cost.inplace.expression
    @classmethod
    def _card_cost_expression(cls) -> ColumnElement[int]:
        item_cost = (
            select(Item.purchase_price + Item.import_fee)
            .where(Item.id == cls.item_id)
            .correlate(cls)
            .scalar_subquery()
        )
        return case((cls.is_cracked.is_(true()), 0), else_=item_cost)

    @hybrid_property
    def total_cost(self) -> int:
        return self.card_cost + (self.grading_fee or 0)

    @total_cost.inplace.expression
    @classmethod
    def _total_cost_expression(cls) -> ColumnElement[int]:
        return cls.card_cost + func.coalesce(cls.grading_fee, 0)

    @hybrid_property
    def return_jpy(self) -> int | None:
        if self.is_cracked:
            return None
        return self.original_item.return_jpy

    @return_jpy.inplace.expression
    @classmethod
    def _return_jpy_expression(cls) -> ColumnElement[int | None]:
        item_return = (
            select(Item.return_jpy).where(Item.id == cls.item_id).correlate(cls).scalar_subquery()
        )
        return case((cls.is_cracked.is_(true()), null()), else_=item_return)

    @hybrid_property
    def net_jpy(self) -> int | None:
        if self.return_jpy is None:
            return None
        return self.return_jpy - self.total_cost

    @net_jpy.inplace.expression
    @classmethod
    def _net_jpy_expression(cls) -> ColumnElement[int | None]:
        return cls.return_jpy - cls.total_cost

    @property
    def is_newest_for_item(self) -> bool:
        """The newest record is the one that determines the item's grade (see Item.grade)"""
        newest = max(self.original_item.submissions, key=lambda r: r.submission_number)
        return newest is self

    @hybrid_property
    def submission_company(self) -> GradingCompany:
        return self.submission.submission_company

    @submission_company.inplace.expression
    @classmethod
    def _submission_company_expression(cls) -> ColumnElement[GradingCompany]:
        return (
            select(Submission.submission_company)
            .where(Submission.id == cls.submission_id)
            .correlate(cls)
            .scalar_subquery()
        )

    @hybrid_property
    def submission_number(self) -> int:
        return self.submission.submission_number

    @submission_number.inplace.expression
    @classmethod
    def _submission_number_expression(cls) -> ColumnElement[int]:
        return (
            select(Submission.submission_number)
            .where(Submission.id == cls.submission_id)
            .correlate(cls)
            .scalar_subquery()
        )


class Refund(Base):
    __tablename__ = 'refunds'

    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: NullableInt = mapped_column(
        ForeignKey('items.id', ondelete='SET NULL'),
        index=True,
        nullable=True,
    )
    refund_amount_usd: Mapped[float] = mapped_column(Float)
    refund_date: Mapped[date] = mapped_column(Date)
    refund_reason: Mapped[RefundReason] = mapped_column(EnumInt(RefundReason), nullable=False)
    usd_to_jpy_rate: Mapped[float] = mapped_column(Float)

    item: Mapped[Item | None] = relationship(viewonly=True)

    @hybrid_property
    def refund_amount_jpy(self) -> int:
        return round(self.refund_amount_usd * self.usd_to_jpy_rate)

    @refund_amount_jpy.inplace.expression
    @classmethod
    def _refund_amount_jpy_expression(cls) -> ColumnElement[int]:
        return cast(func.round(cls.refund_amount_usd * cls.usd_to_jpy_rate, 0), Integer)


class Remuneration(Base):
    __tablename__ = 'remunerations'

    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: NullableInt = mapped_column(
        ForeignKey('items.id', ondelete='SET NULL'),
        index=True,
        nullable=True,
    )
    remuneration_amount_jpy: Mapped[int] = mapped_column(Integer)
    remuneration_date: Mapped[date] = mapped_column(Date)
    remuneration_source: Mapped[RemunerationSource] = mapped_column(
        EnumInt(RemunerationSource),
        nullable=False,
    )

    item: Mapped[Item | None] = relationship(viewonly=True)


class Expense(Base):
    __tablename__ = 'expenses'

    id: Mapped[int] = mapped_column(primary_key=True)
    order_item: Mapped[str] = mapped_column(String)
    order_type: Mapped[ExpenseVariant] = mapped_column(EnumInt(ExpenseVariant), nullable=False)
    volume: Mapped[int] = mapped_column(Integer)
    cost_jpy: Mapped[int] = mapped_column(Integer)
    expense_date: Mapped[date] = mapped_column(Date)
    expense_location: Mapped[ExpenseSource] = mapped_column(EnumInt(ExpenseSource), nullable=False)
