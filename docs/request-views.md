# Pin or share a request list

## Follow up on missing evidence

1. Open **Requests** and choose **Missing evidence** under **Follow-up**. Set the deadline and sorting options you use each morning.
2. Expand **Save or share these filters**. Enter a private name and select **Pin this view**. A pin saves the applied search text, filters and order. It does not store results, selected people or a page cursor.
3. Sign in on another device, select the same organisation and open **Requests**. Choose your pin to reload the first page. The list reflects current permissions, deadlines and newly received evidence.
4. To remove a pin, choose **Unpin** next to its name and confirm. This leaves all verification requests unchanged.

For a colleague, choose **Copy filter link**. The link keeps status, follow-up, deadline and sort order. It excludes the pin name, private search text, organisation, selected people and page number. A colleague opens the link under their own account and current organisation. A search-only view therefore shares the ordinary request list. If clipboard access is unavailable, select and copy the displayed link.

A browser address can include a private search term. Use **Copy filter link** to share a list.

## ذخیره و اشتراک‌گذاری فیلترهای درخواست‌ها

در صفحهٔ درخواست‌ها، «مدارک ناقص» یا «در انتظار پاسخ سرویس» را انتخاب کنید. مهلت و ترتیب نمایش را تنظیم کنید. در بخش «ذخیره یا اشتراک‌گذاری فیلترها» یک نام خصوصی بنویسید و «سنجاق کردن نما» را بزنید. با همان حساب در همان سازمان، از دستگاه دیگر هم می‌توانید این نما را باز کنید. هر بار، نتیجهٔ تازه را از صفحهٔ اول می‌بینید.

برای همکارتان از «کپی پیوند فیلترها» استفاده کنید. نشانی نوار مرورگر ممکن است واژهٔ جست‌وجوی خصوصی شما را داشته باشد. پیوند فیلترها نام نما، متن جست‌وجو و مشخصات افراد را منتقل نمی‌کند. هر نفر فقط درخواست‌هایی را می‌بیند که در سازمان خودش اجازهٔ دسترسی به آن‌ها را دارد.

## Use an organisation package

1. An organisation administrator opens **Check packages**, names the package in Persian and English, selects the necessary checks and creates it.
2. A recruiter in the same organisation opens **Check packages** and searches for either name. The catalogue includes the organisation’s active packages and standard options.
3. Choose **Use this package** to open a request with that option selected. Enter an applicant name and a contact method. Choose the invitation language independently of the interface language and review the purpose and checks before sending.
4. Managers and viewers can inspect the catalogue. The organisation’s recruiting roles can send invitations. If a provider is unavailable, the affected packages remain visible and explain why they cannot be ordered.
5. Archiving a custom package removes it from future orders. Existing requests retain their checks.

To integrate a signed-in workspace, request `GET /v1/org/packages` with `tik.packages:read` and `X-Resana-Org`. The public `GET /v1/packages` returns standard packages only. Administrators use `POST /v1/org/packages` and `DELETE /v1/org/packages/{package_id}`. A recruiter sends the selected `package_id` with the candidate and purpose to `POST /v1/verification-requests`. The service validates organisation access and availability again at submission.

### بسته‌های اختصاصی سازمان

مدیر سازمان در «بسته‌های بررسی» نام فارسی، نام انگلیسی و بررسی‌های مورد نیاز را ثبت می‌کند. مسئول جذب همان سازمان، بسته را با هر یک از دو نام پیدا می‌کند. بعد از انتخاب بسته، نام و شمارهٔ همراه یا ایمیل متقاضی و هدف بررسی را وارد کنید. زبان دعوت‌نامه مستقل از زبان پنل شماست. پیش از ارسال، بررسی‌های انتخابی را مرور کنید.

مدیر استخدام و مشاهده‌گر می‌توانند بسته‌ها را ببینند. برای ارسال دعوت‌نامه به دسترسی مسئول جذب نیاز دارید. اگر سرویس یک بررسی در دسترس نباشد، سفارش بسته ممکن نیست. بایگانی بسته در درخواست‌های قبلی تغییری ایجاد نمی‌کند.

## API

The signed-in member needs `tik.requests:read` and an active request-list role in `X-Resana-Org`. Service and delegated agent tokens cannot read, pin or unpin a person's views.

| Method | Route                            | Result                                                         |
| ------ | -------------------------------- | -------------------------------------------------------------- |
| GET    | `/v1/me/request-views`           | Private list of `id`, `name` and `filters`, newest first       |
| POST   | `/v1/me/request-views`           | 201 with the new ID                                            |
| DELETE | `/v1/me/request-views/{view_id}` | 204 for an owned view, 404 if missing or owned by someone else |

An example POST body follows.

```json
{
  "name": "Morning follow-up",
  "filters": {
    "q": "Designer",
    "status": "in_progress",
    "check_status": "awaiting_input",
    "overdue": false,
    "sort": "due"
  }
}
```

Supply a name of 1–60 characters. Repeated names and a 21st pin return 409. The API rejects unknown filters, cursors and selected records with 422. These filters use the same values as `GET /v1/verification-requests`. The list endpoint checks permissions on every read.

Apply Alembic revision `0005` before updating the API, then update the web app. PostgreSQL row-level security isolates organisations. Tik encrypts each pin's name and filters using the organisation's existing encryption context. Member removal, organisation closure or erasure of the owning account removes pins. An account export includes the owner's private pins.
