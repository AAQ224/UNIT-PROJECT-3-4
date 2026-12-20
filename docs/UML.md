# UML Class Diagram | نماذج البيانات والعلاقات
[README](../README.md) · [Features & User Stories](FEATURES_AND_USER_STORIES.md)

المخطط مستخرج من ملفات models.py الفعلية للنسخة المرفقة. يوضح الكلاسات المخزنة والحقول والارتباطات. الحقول الموروثة من AbstractUser مذكورة أيضاً؛ الموديلز الداخلية لـ Django (Group, Permission) ليست نماذج مخصصة ليمناك. المعرّف id حقل تلقائي؛ نوع AutoField الدقيق تابع لإعدادات Django/المهاجرات.

عدد نماذج الأعمال المخصصة: **15**. لا توجد موديلز مخصصة في main أو dashboard. ServiceQuerySet ليس جدولاً.

## 1. نظرة شاملة على العلاقات

```mermaid
classDiagram
direction LR
class User
class Booking
class EventDemoPayment
class DemoPayment
class Event
class EventNeed
class EventService
class NotificationBroadcast
class Notification
class ProviderProfile
class Review
class Category
class Service
class ServiceImage
class ServiceAvailability
Event "1" -- "0..*" Booking : event
Service "1" -- "0..*" Booking : service
User "0..1" -- "0..*" Booking : cancelled_by
Event "1" -- "0..*" EventDemoPayment : event
Booking "1" -- "0..1" DemoPayment : booking
EventDemoPayment "0..1" -- "0..*" DemoPayment : event_payment
User "1" -- "0..*" Event : owner
Event "1" -- "0..*" EventNeed : event
Event "1" -- "0..*" EventService : event
Service "1" -- "0..*" EventService : service
User "0..1" -- "0..*" NotificationBroadcast : sender
User "0..1" -- "0..*" NotificationBroadcast : target_user
User "1" -- "0..*" Notification : recipient
User "0..1" -- "0..*" Notification : sender
NotificationBroadcast "0..1" -- "0..*" Notification : broadcast
User "1" -- "0..1" ProviderProfile : user
User "0..1" -- "0..*" ProviderProfile : verification_updated_by
User "0..1" -- "0..*" ProviderProfile : status_updated_by
Booking "1" -- "0..1" Review : booking
User "0..1" -- "0..*" Review : moderated_by
ProviderProfile "1" -- "0..*" Service : provider
Category "1" -- "0..*" Service : category
User "0..1" -- "0..*" Service : moderated_by
Service "1" -- "0..*" ServiceImage : service
Service "1" -- "0..*" ServiceAvailability : service
```

المضاعفات: 1 تعني مرجعاً مطلوباً، 0..1 مرجعاً اختيارياً أو علاقة واحد لواحد، 0..* مجموعة سجلات. اتجاه السطر من النموذج المشار إليه إلى النموذج الذي يحمل المفتاح الخارجي.

## 2. الحسابات والمزودون والكتالوج

تظهر حقول النماذج في هذا المجال، والارتباطات الخارجية ككلاسات مرجعية مختصرة.

```mermaid
classDiagram
direction LR
class User {
  +AutoField id
  +CharField password
  +DateTimeField last_login
  +BooleanField is_superuser
  +CharField username
  +CharField first_name
  +CharField last_name
  +EmailField email
  +BooleanField is_staff
  +BooleanField is_active
  +DateTimeField date_joined
  +ManyToManyField groups
  +ManyToManyField user_permissions
  +CharField role
}
class ProviderProfile {
  +AutoField id
  +OneToOneField~User~ user
  +CharField business_name
  +TextField description
  +ImageField logo
  +ImageField cover
  +CharField city
  +CharField address
  +DecimalField latitude
  +DecimalField longitude
  +PositiveIntegerField coverage_radius_km
  +CharField phone
  +EmailField public_email
  +URLField instagram
  +URLField x_url
  +URLField website
  +CharField status
  +CharField verification_status
  +DateTimeField verification_submitted_at
  +TextField rejection_reason
  +DateTimeField verification_updated_at
  +ForeignKey~User~ verification_updated_by
  +TextField suspension_reason
  +DateTimeField status_updated_at
  +ForeignKey~User~ status_updated_by
  +DateTimeField created_at
  +DateTimeField updated_at
}
class Category {
  +AutoField id
  +CharField name
  +SlugField slug
  +CharField icon
  +TextField description
  +JSONField fields_schema
  +BooleanField is_active
  +PositiveSmallIntegerField order
  +DateTimeField created_at
  +DateTimeField updated_at
}
class Service {
  +AutoField id
  +ForeignKey~ProviderProfile~ provider
  +ForeignKey~Category~ category
  +CharField name
  +TextField description
  +DecimalField base_price
  +CharField pricing_unit
  +PositiveIntegerField capacity
  +CharField city
  +CharField address
  +DecimalField latitude
  +DecimalField longitude
  +PositiveIntegerField coverage_radius_km
  +JSONField details
  +JSONField features
  +TextField booking_terms
  +TextField cancellation_terms
  +CharField status
  +CharField moderation_status
  +TextField moderation_reason
  +DateTimeField moderated_at
  +ForeignKey~User~ moderated_by
  +DateTimeField created_at
  +DateTimeField updated_at
}
class ServiceImage {
  +AutoField id
  +ForeignKey~Service~ service
  +ImageField image
  +CharField alt_text
  +PositiveSmallIntegerField order
  +BooleanField is_cover
  +DateTimeField created_at
}
class ServiceAvailability {
  +AutoField id
  +ForeignKey~Service~ service
  +DateField date
  +CharField state
  +DateTimeField created_at
  +DateTimeField updated_at
}
User "1" -- "0..1" ProviderProfile : user
User "0..1" -- "0..*" ProviderProfile : verification_updated_by
User "0..1" -- "0..*" ProviderProfile : status_updated_by
ProviderProfile "1" -- "0..*" Service : provider
Category "1" -- "0..*" Service : category
User "0..1" -- "0..*" Service : moderated_by
Service "1" -- "0..*" ServiceImage : service
Service "1" -- "0..*" ServiceAvailability : service
```

## 3. المناسبات والحجوزات والدفع

تظهر حقول النماذج في هذا المجال، والارتباطات الخارجية ككلاسات مرجعية مختصرة.

```mermaid
classDiagram
direction LR
class Event {
  +AutoField id
  +ForeignKey~User~ owner
  +CharField title
  +CharField event_type
  +DateField date
  +CharField city
  +CharField venue_choice
  +CharField location
  +URLField location_maps_url
  +PositiveIntegerField guests_count
  +DecimalField budget
  +TextField notes
  +BooleanField coordinated_booking
  +DateTimeField created_at
}
class EventNeed {
  +AutoField id
  +ForeignKey~Event~ event
  +CharField category
  +CharField status
}
class EventService {
  +AutoField id
  +ForeignKey~Event~ event
  +ForeignKey~Service~ service
  +PositiveIntegerField quantity
  +DateTimeField created_at
  +DateTimeField updated_at
}
class Booking {
  +AutoField id
  +ForeignKey~Event~ event
  +ForeignKey~Service~ service
  +UUIDField submission_id
  +CharField status
  +TextField rejection_reason
  +TextField cancellation_reason
  +ForeignKey~User~ cancelled_by
  +DecimalField unit_price
  +CharField pricing_unit
  +PositiveIntegerField quantity
  +DecimalField total_price
  +DateField event_date
  +CharField event_city
  +PositiveIntegerField guests_count
  +CharField venue_choice
  +CharField venue_name
  +CharField venue_location
  +URLField venue_maps_url
  +CharField service_name
  +CharField provider_name
  +TextField cancellation_terms
  +DateTimeField created_at
  +DateTimeField updated_at
  +DateTimeField confirmed_at
  +DateTimeField rejected_at
  +DateTimeField cancelled_at
  +DateTimeField completed_at
}
class EventDemoPayment {
  +AutoField id
  +ForeignKey~Event~ event
  +CharField event_title
  +DateField event_date
  +DecimalField amount
  +UUIDField reference
  +DateTimeField created_at
}
class DemoPayment {
  +AutoField id
  +OneToOneField~Booking~ booking
  +ForeignKey~EventDemoPayment~ event_payment
  +DecimalField amount
  +UUIDField reference
  +DateTimeField created_at
}
class Service
class User
Event "1" -- "0..*" Booking : event
Service "1" -- "0..*" Booking : service
User "0..1" -- "0..*" Booking : cancelled_by
Event "1" -- "0..*" EventDemoPayment : event
Booking "1" -- "0..1" DemoPayment : booking
EventDemoPayment "0..1" -- "0..*" DemoPayment : event_payment
User "1" -- "0..*" Event : owner
Event "1" -- "0..*" EventNeed : event
Event "1" -- "0..*" EventService : event
Service "1" -- "0..*" EventService : service
```

## 4. التقييمات والإشعارات

تظهر حقول النماذج في هذا المجال، والارتباطات الخارجية ككلاسات مرجعية مختصرة.

```mermaid
classDiagram
direction LR
class Review {
  +AutoField id
  +OneToOneField~Booking~ booking
  +PositiveSmallIntegerField rating
  +TextField comment
  +BooleanField is_visible
  +TextField moderation_reason
  +ForeignKey~User~ moderated_by
  +DateTimeField moderated_at
  +DateTimeField created_at
  +DateTimeField updated_at
}
class NotificationBroadcast {
  +AutoField id
  +UUIDField confirmation_id
  +ForeignKey~User~ sender
  +CharField audience
  +ForeignKey~User~ target_user
  +CharField title
  +TextField message
  +CharField notification_type
  +PositiveIntegerField recipients_count
  +DateTimeField created_at
}
class Notification {
  +AutoField id
  +ForeignKey~User~ recipient
  +ForeignKey~User~ sender
  +ForeignKey~NotificationBroadcast~ broadcast
  +CharField title
  +TextField message
  +CharField notification_type
  +CharField target_url
  +CharField deduplication_key
  +BooleanField is_read
  +DateTimeField read_at
  +DateTimeField created_at
}
class Booking
class User
User "0..1" -- "0..*" NotificationBroadcast : sender
User "0..1" -- "0..*" NotificationBroadcast : target_user
User "1" -- "0..*" Notification : recipient
User "0..1" -- "0..*" Notification : sender
NotificationBroadcast "0..1" -- "0..*" Notification : broadcast
Booking "1" -- "0..1" Review : booking
User "0..1" -- "0..*" Review : moderated_by
```

## 5. قاموس الحقول (Data Dictionary)

يمثل كل صف تعريفا في المصدر، مع القيود الشائعة. الإشارة FK تشمل ForeignKey وOneToOneField. جميع الحقول المعرفة في نماذج الأعمال مدرجة؛ validators التفصيلية تبقى في ملفات المصدر.

### User
المصدر: `apps/accounts/models.py`

| الحقل | النوع | خصائص |
|---|---|---|
| `id` | `AutoField` | المفتاح الأساسي التلقائي |
| `password` | `CharField` | موروث من AbstractUser |
| `last_login` | `DateTimeField` | موروث من AbstractUser |
| `is_superuser` | `BooleanField` | موروث من AbstractUser |
| `username` | `CharField` | موروث من AbstractUser |
| `first_name` | `CharField` | موروث من AbstractUser |
| `last_name` | `CharField` | موروث من AbstractUser |
| `email` | `EmailField` | موروث من AbstractUser |
| `is_staff` | `BooleanField` | موروث من AbstractUser |
| `is_active` | `BooleanField` | موروث من AbstractUser |
| `date_joined` | `DateTimeField` | موروث من AbstractUser |
| `groups` | `ManyToManyField` | موروث من AbstractUser |
| `user_permissions` | `ManyToManyField` | موروث من AbstractUser |
| `role` | `CharField` | max_length=20؛ default=Role.CUSTOMER؛ choices=Role.choices |

### Booking
المصدر: `apps/bookings/models.py`

| الحقل | النوع | خصائص |
|---|---|---|
| `id` | `AutoField` | المفتاح الأساسي التلقائي |
| `event` | `ForeignKey Event ` | FK → Event؛ PROTECT |
| `service` | `ForeignKey Service ` | FK → Service؛ PROTECT |
| `submission_id` | `UUIDField` | — |
| `status` | `CharField` | max_length=20؛ default=Status.PENDING؛ choices=Status.choices |
| `rejection_reason` | `TextField` | blank=True؛ default='' |
| `cancellation_reason` | `TextField` | blank=True؛ default='' |
| `cancelled_by` | `ForeignKey User ` | FK → User؛ SET_NULL؛ null=True؛ blank=True |
| `unit_price` | `DecimalField` | max_digits=10؛ decimal_places=2 |
| `pricing_unit` | `CharField` | max_length=20؛ choices=Service.PricingUnit.choices |
| `quantity` | `PositiveIntegerField` | — |
| `total_price` | `DecimalField` | max_digits=16؛ decimal_places=2 |
| `event_date` | `DateField` | — |
| `event_city` | `CharField` | max_length=100 |
| `guests_count` | `PositiveIntegerField` | — |
| `venue_choice` | `CharField` | max_length=20؛ choices=Event.VENUE_CHOICES |
| `venue_name` | `CharField` | max_length=120؛ blank=True؛ default='' |
| `venue_location` | `CharField` | max_length=255؛ blank=True؛ default='' |
| `venue_maps_url` | `URLField` | max_length=2048؛ blank=True؛ default='' |
| `service_name` | `CharField` | max_length=120 |
| `provider_name` | `CharField` | max_length=120 |
| `cancellation_terms` | `TextField` | blank=True؛ default='' |
| `created_at` | `DateTimeField` | — |
| `updated_at` | `DateTimeField` | — |
| `confirmed_at` | `DateTimeField` | null=True؛ blank=True |
| `rejected_at` | `DateTimeField` | null=True؛ blank=True |
| `cancelled_at` | `DateTimeField` | null=True؛ blank=True |
| `completed_at` | `DateTimeField` | null=True؛ blank=True |

### EventDemoPayment
المصدر: `apps/bookings/models.py`

| الحقل | النوع | خصائص |
|---|---|---|
| `id` | `AutoField` | المفتاح الأساسي التلقائي |
| `event` | `ForeignKey Event ` | FK → Event؛ PROTECT |
| `event_title` | `CharField` | max_length=150 |
| `event_date` | `DateField` | — |
| `amount` | `DecimalField` | max_digits=20؛ decimal_places=2 |
| `reference` | `UUIDField` | unique=True؛ default=uuid.uuid4 |
| `created_at` | `DateTimeField` | — |

### DemoPayment
المصدر: `apps/bookings/models.py`

| الحقل | النوع | خصائص |
|---|---|---|
| `id` | `AutoField` | المفتاح الأساسي التلقائي |
| `booking` | `OneToOneField Booking ` | FK → Booking؛ PROTECT |
| `event_payment` | `ForeignKey EventDemoPayment ` | FK → EventDemoPayment؛ PROTECT؛ null=True؛ blank=True |
| `amount` | `DecimalField` | max_digits=16؛ decimal_places=2 |
| `reference` | `UUIDField` | unique=True؛ default=uuid.uuid4 |
| `created_at` | `DateTimeField` | — |

### Event
المصدر: `apps/events/models.py`

| الحقل | النوع | خصائص |
|---|---|---|
| `id` | `AutoField` | المفتاح الأساسي التلقائي |
| `owner` | `ForeignKey User ` | FK → User؛ CASCADE |
| `title` | `CharField` | max_length=150 |
| `event_type` | `CharField` | max_length=20؛ choices=EVENT_TYPES |
| `date` | `DateField` | — |
| `city` | `CharField` | max_length=100؛ blank=True؛ default='' |
| `venue_choice` | `CharField` | max_length=20؛ default='later'؛ choices=VENUE_CHOICES |
| `location` | `CharField` | max_length=200؛ blank=True؛ default='' |
| `location_maps_url` | `URLField` | max_length=2048؛ blank=True؛ default='' |
| `guests_count` | `PositiveIntegerField` | — |
| `budget` | `DecimalField` | max_digits=10؛ decimal_places=2؛ null=True؛ blank=True |
| `notes` | `TextField` | blank=True |
| `coordinated_booking` | `BooleanField` | default=False |
| `created_at` | `DateTimeField` | — |

### EventNeed
المصدر: `apps/events/models.py`

| الحقل | النوع | خصائص |
|---|---|---|
| `id` | `AutoField` | المفتاح الأساسي التلقائي |
| `event` | `ForeignKey Event ` | FK → Event؛ CASCADE |
| `category` | `CharField` | max_length=30؛ choices=CATEGORIES |
| `status` | `CharField` | max_length=20؛ default='pending'؛ choices=STATUS_CHOICES |

### EventService
المصدر: `apps/events/models.py`

| الحقل | النوع | خصائص |
|---|---|---|
| `id` | `AutoField` | المفتاح الأساسي التلقائي |
| `event` | `ForeignKey Event ` | FK → Event؛ CASCADE |
| `service` | `ForeignKey Service ` | FK → Service؛ CASCADE |
| `quantity` | `PositiveIntegerField` | default=1 |
| `created_at` | `DateTimeField` | — |
| `updated_at` | `DateTimeField` | — |

### NotificationBroadcast
المصدر: `apps/notifications/models.py`

| الحقل | النوع | خصائص |
|---|---|---|
| `id` | `AutoField` | المفتاح الأساسي التلقائي |
| `confirmation_id` | `UUIDField` | null=True؛ blank=True؛ unique=True |
| `sender` | `ForeignKey User ` | FK → User؛ SET_NULL؛ null=True |
| `audience` | `CharField` | max_length=20؛ choices=Audience.choices |
| `target_user` | `ForeignKey User ` | FK → User؛ SET_NULL؛ null=True؛ blank=True |
| `title` | `CharField` | max_length=150 |
| `message` | `TextField` | — |
| `notification_type` | `CharField` | max_length=20 |
| `recipients_count` | `PositiveIntegerField` | default=0 |
| `created_at` | `DateTimeField` | — |

### Notification
المصدر: `apps/notifications/models.py`

| الحقل | النوع | خصائص |
|---|---|---|
| `id` | `AutoField` | المفتاح الأساسي التلقائي |
| `recipient` | `ForeignKey User ` | FK → User؛ CASCADE |
| `sender` | `ForeignKey User ` | FK → User؛ SET_NULL؛ null=True؛ blank=True |
| `broadcast` | `ForeignKey NotificationBroadcast ` | FK → NotificationBroadcast؛ SET_NULL؛ null=True؛ blank=True |
| `title` | `CharField` | max_length=150 |
| `message` | `TextField` | — |
| `notification_type` | `CharField` | max_length=20؛ default=Type.GENERAL؛ choices=Type.choices |
| `target_url` | `CharField` | max_length=500؛ blank=True |
| `deduplication_key` | `CharField` | max_length=180؛ null=True؛ blank=True؛ default=None |
| `is_read` | `BooleanField` | default=False |
| `read_at` | `DateTimeField` | null=True؛ blank=True |
| `created_at` | `DateTimeField` | — |

### ProviderProfile
المصدر: `apps/providers/models.py`

| الحقل | النوع | خصائص |
|---|---|---|
| `id` | `AutoField` | المفتاح الأساسي التلقائي |
| `user` | `OneToOneField User ` | FK → User؛ CASCADE |
| `business_name` | `CharField` | max_length=120 |
| `description` | `TextField` | max_length=1000؛ blank=True |
| `logo` | `ImageField` | blank=True |
| `cover` | `ImageField` | blank=True |
| `city` | `CharField` | max_length=60؛ blank=True |
| `address` | `CharField` | max_length=255؛ blank=True |
| `latitude` | `DecimalField` | max_digits=9؛ decimal_places=6؛ null=True؛ blank=True |
| `longitude` | `DecimalField` | max_digits=9؛ decimal_places=6؛ null=True؛ blank=True |
| `coverage_radius_km` | `PositiveIntegerField` | null=True؛ blank=True |
| `phone` | `CharField` | max_length=15؛ blank=True |
| `public_email` | `EmailField` | blank=True |
| `instagram` | `URLField` | blank=True |
| `x_url` | `URLField` | blank=True |
| `website` | `URLField` | blank=True |
| `status` | `CharField` | max_length=20؛ default=Status.ACTIVE؛ choices=Status.choices |
| `verification_status` | `CharField` | max_length=20؛ default=Verification.PENDING؛ choices=Verification.choices |
| `verification_submitted_at` | `DateTimeField` | null=True؛ blank=True |
| `rejection_reason` | `TextField` | blank=True؛ default='' |
| `verification_updated_at` | `DateTimeField` | null=True؛ blank=True |
| `verification_updated_by` | `ForeignKey User ` | FK → User؛ SET_NULL؛ null=True؛ blank=True |
| `suspension_reason` | `TextField` | blank=True؛ default='' |
| `status_updated_at` | `DateTimeField` | null=True؛ blank=True |
| `status_updated_by` | `ForeignKey User ` | FK → User؛ SET_NULL؛ null=True؛ blank=True |
| `created_at` | `DateTimeField` | — |
| `updated_at` | `DateTimeField` | — |

### Review
المصدر: `apps/reviews/models.py`

| الحقل | النوع | خصائص |
|---|---|---|
| `id` | `AutoField` | المفتاح الأساسي التلقائي |
| `booking` | `OneToOneField Booking ` | FK → Booking؛ PROTECT |
| `rating` | `PositiveSmallIntegerField` | — |
| `comment` | `TextField` | max_length=1000؛ blank=True؛ default='' |
| `is_visible` | `BooleanField` | default=True |
| `moderation_reason` | `TextField` | blank=True؛ default='' |
| `moderated_by` | `ForeignKey User ` | FK → User؛ SET_NULL؛ null=True؛ blank=True |
| `moderated_at` | `DateTimeField` | null=True؛ blank=True |
| `created_at` | `DateTimeField` | — |
| `updated_at` | `DateTimeField` | — |

### Category
المصدر: `apps/services/models.py`

| الحقل | النوع | خصائص |
|---|---|---|
| `id` | `AutoField` | المفتاح الأساسي التلقائي |
| `name` | `CharField` | max_length=100 |
| `slug` | `SlugField` | max_length=60؛ unique=True |
| `icon` | `CharField` | max_length=50؛ blank=True؛ default='bi-grid' |
| `description` | `TextField` | blank=True |
| `fields_schema` | `JSONField` | blank=True؛ default=list |
| `is_active` | `BooleanField` | default=True |
| `order` | `PositiveSmallIntegerField` | default=0 |
| `created_at` | `DateTimeField` | — |
| `updated_at` | `DateTimeField` | — |

### Service
المصدر: `apps/services/models.py`

| الحقل | النوع | خصائص |
|---|---|---|
| `id` | `AutoField` | المفتاح الأساسي التلقائي |
| `provider` | `ForeignKey ProviderProfile ` | FK → ProviderProfile؛ CASCADE |
| `category` | `ForeignKey Category ` | FK → Category؛ PROTECT |
| `name` | `CharField` | max_length=120 |
| `description` | `TextField` | max_length=1500 |
| `base_price` | `DecimalField` | max_digits=10؛ decimal_places=2 |
| `pricing_unit` | `CharField` | max_length=20؛ choices=PricingUnit.choices |
| `capacity` | `PositiveIntegerField` | null=True؛ blank=True |
| `city` | `CharField` | max_length=60؛ blank=True |
| `address` | `CharField` | max_length=255؛ blank=True |
| `latitude` | `DecimalField` | max_digits=9؛ decimal_places=6؛ null=True؛ blank=True |
| `longitude` | `DecimalField` | max_digits=9؛ decimal_places=6؛ null=True؛ blank=True |
| `coverage_radius_km` | `PositiveIntegerField` | null=True؛ blank=True |
| `details` | `JSONField` | blank=True؛ default=dict |
| `features` | `JSONField` | blank=True؛ default=list |
| `booking_terms` | `TextField` | blank=True |
| `cancellation_terms` | `TextField` | blank=True |
| `status` | `CharField` | max_length=20؛ default=Status.DRAFT؛ choices=Status.choices |
| `moderation_status` | `CharField` | max_length=20؛ default=ModerationStatus.ACTIVE؛ choices=ModerationStatus.choices |
| `moderation_reason` | `TextField` | max_length=1000؛ blank=True؛ default='' |
| `moderated_at` | `DateTimeField` | null=True؛ blank=True |
| `moderated_by` | `ForeignKey User ` | FK → User؛ SET_NULL؛ null=True؛ blank=True |
| `created_at` | `DateTimeField` | — |
| `updated_at` | `DateTimeField` | — |

### ServiceImage
المصدر: `apps/services/models.py`

| الحقل | النوع | خصائص |
|---|---|---|
| `id` | `AutoField` | المفتاح الأساسي التلقائي |
| `service` | `ForeignKey Service ` | FK → Service؛ CASCADE |
| `image` | `ImageField` | — |
| `alt_text` | `CharField` | max_length=150؛ blank=True |
| `order` | `PositiveSmallIntegerField` | default=0 |
| `is_cover` | `BooleanField` | default=False |
| `created_at` | `DateTimeField` | — |

### ServiceAvailability
المصدر: `apps/services/models.py`

| الحقل | النوع | خصائص |
|---|---|---|
| `id` | `AutoField` | المفتاح الأساسي التلقائي |
| `service` | `ForeignKey Service ` | FK → Service؛ CASCADE |
| `date` | `DateField` | — |
| `state` | `CharField` | max_length=20؛ choices=State.choices |
| `created_at` | `DateTimeField` | — |
| `updated_at` | `DateTimeField` | — |

## 6. القيود وقواعد العلاقات

- User يرث صلاحيات Django، وله علاقات M:N مع Group وPermission عبر جداول Django الوسيطة.
- Event وService مرتبطان من خلال EventService للاختيارات؛ Booking يمثل الطلب الفعلي ويحتفظ بلقطة السعر والبيانات.
- Review مرتبط بحجز واحد؛ DemoPayment مرتبط بحجز واحد، وقد يرتبط بدفعة مناسبة جماعية.
- NotificationBroadcast يربط عدة إشعارات بمستلمين، مع مرجع مرسل و/أو مستخدم مستهدف اختياري.
- علاقات الحذف CASCADE وPROTECT وSET_NULL موثقة في قاموس الحقول.

### قيود قاعدة البيانات من المصدر

- **Booking**: `models.CheckConstraint(condition=Q(quantity__gte=1), name='booking_quantity_gte_1')`
- **Booking**: `models.CheckConstraint(condition=Q(guests_count__gte=1), name='booking_guests_gte_1')`
- **Booking**: `models.CheckConstraint(condition=Q(unit_price__gte=0), name='booking_unit_price_gte_0')`
- **Booking**: `models.CheckConstraint(condition=Q(total_price__gte=0), name='booking_total_price_gte_0')`
- **Booking**: `models.CheckConstraint(condition=Q(status__in=['pending', 'confirmed', 'rejected', 'cancelled', 'completed']), name='booking_valid_status')`
- **Booking**: `models.CheckConstraint(condition=Q(pricing_unit__in=['per_event', 'per_hour', 'per_guest', 'per_day', 'per_item']), name='booking_valid_pricing_unit')`
- **Booking**: `models.UniqueConstraint(fields=['event', 'service'], condition=Q(status__in=['pending', 'confirmed', 'completed']), name='booking_unique_event_service_active')`
- **Booking**: `models.UniqueConstraint(fields=['service', 'event_date'], condition=Q(status__in=['confirmed', 'completed']), name='booking_unique_service_day')`
- **Booking**: `models.UniqueConstraint(fields=['submission_id', 'service'], name='booking_unique_submission_service')`
- **Booking**: `models.CheckConstraint(condition=~Q(status='rejected') | ~Q(rejection_reason=''), name='booking_rejection_reason_required')`
- **Booking**: `models.CheckConstraint(condition=~Q(status='cancelled') | ~Q(cancellation_reason=''), name='booking_cancel_reason_required')`
- **EventDemoPayment**: `models.CheckConstraint(condition=Q(amount__gte=0), name='event_demo_payment_amount_gte_0')`
- **DemoPayment**: `models.CheckConstraint(condition=Q(amount__gte=0), name='demo_payment_amount_gte_0')`
- **EventNeed**: `unique_together=['event', 'category']`
- **EventService**: `models.UniqueConstraint(fields=['event', 'service'], name='unique_event_selected_service')`
- **EventService**: `models.CheckConstraint(condition=models.Q(quantity__gte=1), name='event_service_quantity_gte_1')`
- **Notification**: `models.UniqueConstraint(fields=['recipient', 'deduplication_key'], condition=models.Q(deduplication_key__isnull=False), name='unique_notification_recipient_key')`
- **Review**: `models.CheckConstraint(condition=Q(rating__gte=1, rating__lte=5), name='review_rating_range')`
- **Service**: `models.UniqueConstraint(fields=['provider', 'name'], name='unique_service_name_per_provider')`
- **Service**: `models.CheckConstraint(condition=Q(base_price__gte=0), name='service_price_non_negative')`
- **Service**: `models.CheckConstraint(condition=Q(moderation_status__in=['active', 'suspended']), name='service_valid_moderation_status')`
- **Service**: `models.CheckConstraint(condition=Q(moderation_status='active') | Q(moderation_status='suspended') & ~Q(moderation_reason='') & Q(moderated_at__isnull=False), name='service_suspension_requires_decision')`
- **ServiceImage**: `models.UniqueConstraint(fields=['service'], condition=Q(is_cover=True), name='one_cover_image_per_service')`
- **ServiceAvailability**: `models.UniqueConstraint(fields=['service', 'date'], name='unique_availability_per_day')`

**ملاحظات:** ليس Gemini أو البريد أو Google Maps أو محرك الدفع المحاكى جدولاً مستقلاً خارج النماذج المعروضة. حالات الحجز والتوفر والتحقق تطبق كذلك في طبقة الخدمات.
