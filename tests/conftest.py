import re
from collections.abc import (
    Callable,
    Generator,
    Sized,
)
from datetime import date
from typing import (
    Any,
    TypedDict,
    Unpack,
)

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import (
    Session,
    sessionmaker,
)

from main import app
from src import item_enums
from src.analytics import PurchaseGroup
from src.database import (
    Base,
    get_db,
)
from src.models import (
    Expense,
    GradingRecord,
    Item,
    Refund,
    Remuneration,
    Submission,
)
from src.schemas import (
    ExpenseCreate,
    ItemBase,
    ItemCreate,
    RefundCreate,
    RemunerationCreate,
)

TEST_DATABASE_URL = 'sqlite:///:memory:'


@pytest.fixture(scope='session')
def engine() -> Generator[Engine, None, None]:
    engine = create_engine(TEST_DATABASE_URL, connect_args={'check_same_thread': False})
    Base.metadata.create_all(bind=engine)
    yield engine
    engine.dispose()


@pytest.fixture
def db_session(engine: Engine) -> Generator[Session, None, None]:
    connection = engine.connect()
    transaction = connection.begin()
    sessionlocal = sessionmaker(bind=connection)
    db = sessionlocal()
    try:
        yield db
    finally:
        db.close()
        if transaction.is_active:
            transaction.rollback()
        connection.close()


@pytest.fixture
def client(db_session: Session) -> Generator[TestClient, None, None]:
    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        # No `with` block: entering the TestClient context runs the app lifespan, which
        # touches the real database via get_engine(). The test engine already has its
        # tables, so tests must not run the lifespan.
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


class ItemTD(TypedDict, total=False):
    idx: int
    name: str
    set_name: str
    category: item_enums.Category
    language: item_enums.Language
    qualifiers: list[item_enums.Qualifier] | None
    details: str | None
    purchase_date: date
    purchase_price: int
    status: item_enums.Status
    intent: item_enums.Intent
    import_fee: int
    purchase_grading_company: item_enums.GradingCompany
    purchase_grade: float | None
    purchase_cert: float | None
    list_price: float | None
    list_type: item_enums.ListingType
    list_date: date | None
    selling_platform: item_enums.SellingPlatform | None
    sale_total: float | None
    sale_date: date | None
    shipping: float | None
    sale_fee: float | None
    jpy_exchange_rate: float | None
    group_discount: bool
    object_variant: item_enums.ObjectVariant
    audit_target: bool
    cracked_from_purchase: bool


class ItemFactory:
    def get(
        self,
        idx: int = 1,
        name: str = 'TESTER',
        set_name: str = 'Base Set',
        category: item_enums.Category = item_enums.Category.CARD,
        language: item_enums.Language = item_enums.Language.KOREAN,
        qualifiers: list[item_enums.Qualifier] | None = None,
        details: str | None = None,
        purchase_date: date = date(2025, 5, 5),
        purchase_price: int = 1000,
        status: item_enums.Status = item_enums.Status.STORAGE,
        intent: item_enums.Intent = item_enums.Intent.SELL,
        import_fee: int = 0,
        purchase_grading_company: item_enums.GradingCompany = item_enums.GradingCompany.RAW,
        purchase_grade: float | None = None,
        purchase_cert: float | None = None,
        list_price: float | None = None,
        list_type: item_enums.ListingType = item_enums.ListingType.NO_LIST,
        list_date: date | None = None,
        selling_platform: item_enums.SellingPlatform | None = None,
        sale_total: float | None = None,
        sale_date: date | None = None,
        shipping: float | None = None,
        sale_fee: float | None = None,
        jpy_exchange_rate: float | None = None,
        group_discount: bool = False,
        object_variant: item_enums.ObjectVariant = item_enums.ObjectVariant.STANDARD,
        audit_target: bool = False,
        cracked_from_purchase: bool = False,
    ) -> Item:
        if qualifiers is None:
            qualifiers = []
        return Item(
            id=idx,
            name=name,
            set_name=set_name,
            category=category,
            language=language,
            qualifiers=qualifiers,
            details=details,
            purchase_date=purchase_date,
            purchase_price=purchase_price,
            status=status,
            intent=intent,
            import_fee=import_fee,
            purchase_grading_company=purchase_grading_company,
            purchase_grade=purchase_grade,
            purchase_cert=purchase_cert,
            list_price=list_price,
            list_type=list_type,
            list_date=list_date,
            selling_platform=selling_platform,
            sale_total=sale_total,
            sale_date=sale_date,
            shipping=shipping,
            sale_fee=sale_fee,
            jpy_exchange_rate=jpy_exchange_rate,
            group_discount=group_discount,
            object_variant=object_variant,
            audit_target=audit_target,
            cracked_from_purchase=cracked_from_purchase,
        )


@pytest.fixture
def item_factory() -> ItemFactory:
    return ItemFactory()


class PurchaseGradingTD(TypedDict):
    purchase_grading_company: item_enums.GradingCompany
    purchase_grade: float | None
    purchase_cert: int | None


def purchase_grading(grade: float | None) -> PurchaseGradingTD:
    """The purchase grading fields as a valid set: graded by PSA, or RAW when grade is None"""
    if grade is None:
        return {
            'purchase_grading_company': item_enums.GradingCompany.RAW,
            'purchase_grade': None,
            'purchase_cert': None,
        }
    return {
        'purchase_grading_company': item_enums.GradingCompany.PSA,
        'purchase_grade': grade,
        'purchase_cert': 12345678,
    }


def closed_item(item_factory: ItemFactory) -> Item:
    return item_factory.get(
        idx=1,
        status=item_enums.Status.CLOSED,
        intent=item_enums.Intent.SELL,
        list_type=item_enums.ListingType.AUCTION,
        list_price=2000.0,
        list_date=date(2026, 1, 1),
        selling_platform=item_enums.SellingPlatform.EBAY,
        sale_total=3000.0,
        sale_date=date(2026, 2, 1),
        shipping=500.0,
        sale_fee=300.0,
        jpy_exchange_rate=150.0,
    )


class ItemBaseFactory:
    def get(
        self,
        name: str = 'TESTER',
        set_name: str = 'Base Set',
        category: item_enums.Category = item_enums.Category.CARD,
        language: item_enums.Language = item_enums.Language.KOREAN,
        qualifiers: list[item_enums.Qualifier] | None = None,
        details: str | None = None,
        purchase_date: date = date(2025, 5, 5),
        purchase_price: int = 1000,
        status: item_enums.Status = item_enums.Status.STORAGE,
        intent: item_enums.Intent = item_enums.Intent.SELL,
        import_fee: int = 0,
        purchase_grading_company: item_enums.GradingCompany = item_enums.GradingCompany.RAW,
        purchase_grade: float | None = None,
        purchase_cert: int | None = None,
        list_price: float | None = None,
        list_type: item_enums.ListingType = item_enums.ListingType.NO_LIST,
        list_date: date | None = None,
        selling_platform: item_enums.SellingPlatform | None = None,
        sale_total: float | None = None,
        sale_date: date | None = None,
        shipping: float | None = None,
        sale_fee: float | None = None,
        jpy_exchange_rate: float | None = None,
        group_discount: bool = False,
        object_variant: item_enums.ObjectVariant = item_enums.ObjectVariant.STANDARD,
        audit_target: bool = False,
        cracked_from_purchase: bool = False,
    ) -> ItemBase:
        if qualifiers is None:
            qualifiers = []
        return ItemBase(
            name=name,
            set_name=set_name,
            category=category,
            language=language,
            qualifiers=qualifiers,
            details=details,
            purchase_date=purchase_date,
            purchase_price=purchase_price,
            status=status,
            intent=intent,
            import_fee=import_fee,
            purchase_grading_company=purchase_grading_company,
            purchase_grade=purchase_grade,
            purchase_cert=purchase_cert,
            list_price=list_price,
            list_type=list_type,
            list_date=list_date,
            selling_platform=selling_platform,
            sale_total=sale_total,
            sale_date=sale_date,
            shipping=shipping,
            sale_fee=sale_fee,
            jpy_exchange_rate=jpy_exchange_rate,
            group_discount=group_discount,
            object_variant=object_variant,
            audit_target=audit_target,
            cracked_from_purchase=cracked_from_purchase,
        )


@pytest.fixture
def item_base_factory() -> ItemBaseFactory:
    return ItemBaseFactory()


class ItemCreateFactory:
    def get(
        self,
        name: str = 'TESTER',
        set_name: str = 'Base Set',
        category: item_enums.Category = item_enums.Category.CARD,
        language: item_enums.Language = item_enums.Language.KOREAN,
        qualifiers: list[item_enums.Qualifier] | None = None,
        details: str | None = None,
        purchase_date: date = date(2025, 5, 5),
        purchase_price: int = 1000,
        status: item_enums.Status = item_enums.Status.STORAGE,
        intent: item_enums.Intent = item_enums.Intent.SELL,
        import_fee: int = 0,
        purchase_grading_company: item_enums.GradingCompany = item_enums.GradingCompany.RAW,
        purchase_grade: float | None = None,
        purchase_cert: int | None = None,
        list_price: float | None = None,
        list_type: item_enums.ListingType = item_enums.ListingType.NO_LIST,
        list_date: date | None = None,
        selling_platform: item_enums.SellingPlatform | None = None,
        sale_total: float | None = None,
        sale_date: date | None = None,
        shipping: float | None = None,
        sale_fee: float | None = None,
        jpy_exchange_rate: float | None = None,
        group_discount: bool = False,
        object_variant: item_enums.ObjectVariant = item_enums.ObjectVariant.STANDARD,
        audit_target: bool = False,
        cracked_from_purchase: bool = False,
    ) -> ItemCreate:
        if qualifiers is None:
            qualifiers = []
        return ItemCreate(
            name=name,
            set_name=set_name,
            category=category,
            language=language,
            qualifiers=qualifiers,
            details=details,
            purchase_date=purchase_date,
            purchase_price=purchase_price,
            status=status,
            intent=intent,
            import_fee=import_fee,
            purchase_grading_company=purchase_grading_company,
            purchase_grade=purchase_grade,
            purchase_cert=purchase_cert,
            list_price=list_price,
            list_type=list_type,
            list_date=list_date,
            selling_platform=selling_platform,
            sale_total=sale_total,
            sale_date=sale_date,
            shipping=shipping,
            sale_fee=sale_fee,
            jpy_exchange_rate=jpy_exchange_rate,
            group_discount=group_discount,
            object_variant=object_variant,
            audit_target=audit_target,
            cracked_from_purchase=cracked_from_purchase,
        )


@pytest.fixture
def item_create_factory() -> ItemCreateFactory:
    return ItemCreateFactory()


class GradingRecordFactory:
    def get(
        self,
        idx: int = 1,
        item_id: int = 100,
        submission_id: int = 1,
        grading_fee: int | None = None,
        grade: float | None = None,
        cert: int | None = None,
        is_cracked: bool = False,
    ) -> GradingRecord:
        return GradingRecord(
            id=idx,
            item_id=item_id,
            submission_id=submission_id,
            grading_fee=grading_fee,
            grade=grade,
            cert=cert,
            is_cracked=is_cracked,
        )


@pytest.fixture
def grading_record_factory() -> GradingRecordFactory:
    return GradingRecordFactory()


class SubmissionFactory:
    def get(
        self,
        idx: int = 0,
        submission_number: int = 1,
        submission_company: item_enums.GradingCompany = item_enums.GradingCompany.PSA,
        submission_date: date | None = None,
        return_date: date | None = None,
        break_even_date: date | None = None,
    ) -> Submission:
        return Submission(
            id=idx,
            submission_number=submission_number,
            submission_company=submission_company,
            submission_date=submission_date,
            return_date=return_date,
            break_even_date=break_even_date,
        )


@pytest.fixture
def submission_factory() -> SubmissionFactory:
    return SubmissionFactory()


class RefundFactory:
    def get(
        self,
        idx: int = 1,
        item_id: int | None = None,
        refund_amount_usd: float = 100.0,
        refund_date: date = date(2026, 3, 1),
        refund_reason: item_enums.RefundReason = item_enums.RefundReason.OTHER,
        usd_to_jpy_rate: float = 150.0,
    ) -> Refund:
        return Refund(
            id=idx,
            item_id=item_id,
            refund_amount_usd=refund_amount_usd,
            refund_date=refund_date,
            refund_reason=refund_reason,
            usd_to_jpy_rate=usd_to_jpy_rate,
        )


@pytest.fixture
def refund_factory() -> RefundFactory:
    return RefundFactory()


class RefundCreateFactory:
    def get(
        self,
        item_id: int | None = None,
        refund_amount_usd: float = 100.0,
        refund_date: date = date(2026, 3, 1),
        refund_reason: item_enums.RefundReason = item_enums.RefundReason.OTHER,
        usd_to_jpy_rate: float = 150.0,
    ) -> RefundCreate:
        return RefundCreate(
            item_id=item_id,
            refund_amount_usd=refund_amount_usd,
            refund_date=refund_date,
            refund_reason=refund_reason,
            usd_to_jpy_rate=usd_to_jpy_rate,
        )


@pytest.fixture
def refund_create_factory() -> RefundCreateFactory:
    return RefundCreateFactory()


class RemunerationFactory:
    def get(
        self,
        idx: int = 1,
        item_id: int | None = None,
        remuneration_amount_jpy: int = 15000,
        remuneration_date: date = date(2026, 3, 1),
        remuneration_source: item_enums.RemunerationSource = item_enums.RemunerationSource.OTHER,
    ) -> Remuneration:
        return Remuneration(
            id=idx,
            item_id=item_id,
            remuneration_amount_jpy=remuneration_amount_jpy,
            remuneration_date=remuneration_date,
            remuneration_source=remuneration_source,
        )


@pytest.fixture
def remuneration_factory() -> RemunerationFactory:
    return RemunerationFactory()


class RemunerationCreateFactory:
    def get(
        self,
        item_id: int | None = None,
        remuneration_amount_jpy: int = 15000,
        remuneration_date: date = date(2026, 3, 1),
        remuneration_source: item_enums.RemunerationSource = item_enums.RemunerationSource.OTHER,
    ) -> RemunerationCreate:
        return RemunerationCreate(
            item_id=item_id,
            remuneration_amount_jpy=remuneration_amount_jpy,
            remuneration_date=remuneration_date,
            remuneration_source=remuneration_source,
        )


@pytest.fixture
def remuneration_create_factory() -> RemunerationCreateFactory:
    return RemunerationCreateFactory()


class ExpenseFactory:
    def get(
        self,
        idx: int = 1,
        order_item: str = 'Sleeves',
        order_type: item_enums.ExpenseVariant = item_enums.ExpenseVariant.OTHER,
        volume: int = 1,
        cost_jpy: int = 1000,
        expense_date: date = date(2026, 3, 1),
        expense_location: item_enums.ExpenseSource = item_enums.ExpenseSource.OTHER,
    ) -> Expense:
        return Expense(
            id=idx,
            order_item=order_item,
            order_type=order_type,
            volume=volume,
            cost_jpy=cost_jpy,
            expense_date=expense_date,
            expense_location=expense_location,
        )


@pytest.fixture
def expense_factory() -> ExpenseFactory:
    return ExpenseFactory()


class ExpenseCreateFactory:
    def get(
        self,
        order_item: str = 'Sleeves',
        order_type: item_enums.ExpenseVariant = item_enums.ExpenseVariant.OTHER,
        volume: int = 1,
        cost_jpy: int = 1000,
        expense_date: date = date(2026, 3, 1),
        expense_location: item_enums.ExpenseSource = item_enums.ExpenseSource.OTHER,
    ) -> ExpenseCreate:
        return ExpenseCreate(
            order_item=order_item,
            order_type=order_type,
            volume=volume,
            cost_jpy=cost_jpy,
            expense_date=expense_date,
            expense_location=expense_location,
        )


@pytest.fixture
def expense_create_factory() -> ExpenseCreateFactory:
    return ExpenseCreateFactory()


@pytest.fixture
def item_with_submissions_factory(
    db_session: Session,
    item_factory: ItemFactory,
    grading_record_factory: GradingRecordFactory,
    submission_factory: SubmissionFactory,
) -> Callable[[Any], Item]:
    def get(
        grading_record_ids: list[int] | None = None,
        submission_ids: list[int] | None = None,
        submission_numbers: list[int] | None = None,
        submission_companies: list[item_enums.GradingCompany] | None = None,
        submission_dates: list[date | None] | None = None,
        grading_fees: list[int] | None = None,
        grades: list[float] | None = None,
        certs: list[int] | None = None,
        is_cracked_flags: list[bool] | None = None,
        return_dates: list[date | None] | None = None,
        break_even_dates: list[date | None] | None = None,
        **item_kwargs: Unpack[ItemTD],
    ) -> Item:
        grading_record_ids_ = grading_record_ids or [1]
        submission_ids_ = submission_ids or [1]
        submission_numbers_ = submission_numbers or [1]
        submission_companies_ = submission_companies or len(grading_record_ids_) * [
            item_enums.GradingCompany.PSA,
        ]
        submission_dates_ = submission_dates or len(grading_record_ids_) * [None]
        grading_fees_ = grading_fees or len(grading_record_ids_) * [None]
        grades_ = grades or len(grading_record_ids_) * [None]
        certs_ = certs or len(grading_record_ids_) * [None]
        is_cracked_flags_ = is_cracked_flags or len(grading_record_ids_) * [False]
        return_dates_ = return_dates or len(grading_record_ids_) * [None]
        break_even_dates_ = break_even_dates or len(grading_record_ids_) * [None]

        # input validation
        input_lists: list[Sized] = [
            grading_record_ids_,
            submission_ids_,
            submission_numbers_,
            submission_companies_,
            submission_dates_,
            grading_fees_,
            grades_,
            certs_,
            is_cracked_flags_,
            return_dates_,
            break_even_dates_,
        ]
        assert len({len(lst) for lst in input_lists}) == 1

        sub_ids_indices_map: dict[int, list[int]] = {}
        for i, sub_id in enumerate(submission_ids_):
            if sub_id not in sub_ids_indices_map:
                sub_ids_indices_map[sub_id] = []
            sub_ids_indices_map[sub_id].append(i)

        for sub_id, sub_indices in sub_ids_indices_map.items():
            # input validation
            sub_numbers = [submission_numbers_[i] for i in sub_indices]
            assert len(set(sub_numbers)) == 1
            sub_companies = [submission_companies_[i] for i in sub_indices]
            assert len(set(sub_companies)) == 1
            sub_submit_dates = [submission_dates_[i] for i in sub_indices]
            assert len(set(sub_submit_dates)) == 1
            sub_return_dates = [return_dates_[i] for i in sub_indices]
            assert len(set(sub_return_dates)) == 1
            sub_break_even_dates = [break_even_dates_[i] for i in sub_indices]
            assert len(set(sub_break_even_dates)) == 1
            submission = submission_factory.get(
                idx=sub_id,
                submission_number=sub_numbers[0],
                submission_company=sub_companies[0],
                submission_date=sub_submit_dates[0],
                return_date=sub_return_dates[0],
                break_even_date=sub_break_even_dates[0],
            )
            db_session.add(submission)

        item = item_factory.get(**item_kwargs)
        db_session.add(item)
        db_session.flush()
        records = [
            grading_record_factory.get(
                idx=grading_record_ids_[i],
                item_id=item.id,
                submission_id=submission_ids_[i],
                grading_fee=grading_fees_[i],
                grade=grades_[i],
                cert=certs_[i],
                is_cracked=is_cracked_flags_[i],
            )
            for i in range(len(grading_record_ids_))
        ]
        if len(records) > 0:
            db_session.add_all(records)

        db_session.commit()
        db_session.refresh(item)
        return item

    return get


def purchase_group(
    *,
    year: int = 2026,
    set_name: str = 'Base Set',
    status: item_enums.Status = item_enums.Status.STORAGE,
    object_variant: item_enums.ObjectVariant = item_enums.ObjectVariant.STANDARD,
    route: item_enums.Route = item_enums.Route.RAW_KEEP,
    count: int = 1,
    amount: int = 0,
) -> PurchaseGroup:
    return PurchaseGroup(
        year=year,
        set_name=set_name,
        language=item_enums.Language.JAPANESE,
        status=status,
        object_variant=object_variant,
        route=route,
        count=count,
        amount=amount,
    )


def form_field_names(html: str) -> set[str]:
    form = html[html.index('<form method="post"') : html.index('</form>')]
    return set(re.findall(r'<(?:input|select|textarea)[^>]*name="(\w+)"', form))


def column_values(obj: Base) -> dict[str, object]:
    return {c.name: getattr(obj, c.name) for c in obj.__table__.columns if c.name != 'id'}


@pytest.fixture
def records_across_submissions(
    db_session: Session,
    item_factory: ItemFactory,
    submission_factory: SubmissionFactory,
    grading_record_factory: GradingRecordFactory,
) -> list[GradingRecord]:
    """Records 1-5 in submissions 2, 1, 2, 3, 1, so newest-first order is 4, 3, 1, 5, 2"""
    submissions = [submission_factory.get(idx=n, submission_number=n) for n in (1, 2, 3)]
    items = [item_factory.get(idx=i, name=f'ITEM_{i}') for i in range(1, 6)]
    db_session.add_all([*submissions, *items])
    db_session.flush()
    records = [
        grading_record_factory.get(idx=i, item_id=i, submission_id=sub)
        for i, sub in zip(range(1, 6), (2, 1, 2, 3, 1), strict=True)
    ]
    db_session.add_all(records)
    db_session.flush()
    return records


@pytest.fixture
def records_for_search(item_with_submissions_factory: Callable[..., Item]) -> None:
    """Records 1 (cracked) and 2 belong to a sold item, record 3 (pending) to an unsold item"""
    item_with_submissions_factory(
        idx=1,
        name='Golem',
        language=item_enums.Language.JAPANESE,
        qualifiers=[],
        grading_record_ids=[1, 2],
        submission_ids=[1, 2],
        submission_numbers=[10, 20],
        submission_dates=[date(2025, 1, 1), date(2025, 2, 1)],
        grading_fees=[1000, 2000],
        grades=[8.0, 9.0],
        certs=[111, 222],
        is_cracked_flags=[True, False],
        purchase_price=1000,
        import_fee=100,
        sale_total=50.0,
        shipping=1.0,
        sale_fee=1.0,
        jpy_exchange_rate=100.0,
    )
    item_with_submissions_factory(
        idx=2,
        name='Unown',
        language=item_enums.Language.ENGLISH,
        qualifiers=[item_enums.Qualifier.CRYSTAL],
        grading_record_ids=[3],
        submission_ids=[3],
        submission_numbers=[30],
        submission_companies=[item_enums.GradingCompany.CGC],
        submission_dates=[date(2025, 3, 1)],
        status=item_enums.Status.SUBMITTED,
        purchase_price=5000,
        import_fee=0,
    )


@pytest.fixture
def items_for_totals(
    db_session: Session,
    item_factory: ItemFactory,
    item_with_submissions_factory: Callable[..., Item],
) -> list[Item]:
    unsold = item_with_submissions_factory(
        idx=1,
        name='Alpha',
        purchase_price=1000,
        import_fee=200,
        grading_fees=[3000],
    )
    sold = item_factory.get(
        idx=2,
        name='Beta',
        purchase_price=2000,
        selling_platform=item_enums.SellingPlatform.EBAY,
        sale_total=100,
        shipping=10,
        sale_fee=10,
        jpy_exchange_rate=150,
    )
    db_session.add(sold)
    db_session.flush()
    return [unsold, sold]


def totals_row(html: str) -> str:
    start = html.index('totals-table')
    return html[start : html.index('</tr>', start)]


@pytest.fixture
def submissions_for_totals(
    item_with_submissions_factory: Callable[..., Item],
) -> list[Submission]:
    """A submission with one sold card and another with one unsold card, totalling:
    grading 3,000, return 4,800, profit -2,200, profit on sold 2,800, 1 sold and 1 closed
    """
    sold = item_with_submissions_factory(
        idx=1,
        grading_record_ids=[1],
        submission_ids=[1],
        submission_numbers=[1],
        grading_fees=[1000],
        purchase_price=1000,
        sale_total=50.0,
        shipping=1.0,
        sale_fee=1.0,
        jpy_exchange_rate=100.0,
    )
    unsold = item_with_submissions_factory(
        idx=2,
        grading_record_ids=[2],
        submission_ids=[2],
        submission_numbers=[2],
        grading_fees=[2000],
        purchase_price=3000,
    )
    return [sold.submissions[0].submission, unsold.submissions[0].submission]
