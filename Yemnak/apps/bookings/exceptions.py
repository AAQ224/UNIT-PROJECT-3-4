class BookingError(Exception):
    default_message = "تعذر تنفيذ العملية."

    def __init__(self, message=None):
        self.message = message or self.default_message
        super().__init__(self.message)


class BookingConflictError(BookingError):
    default_message = "هذا الموعد غير متاح لهذه الخدمة."


class PriceChangedError(BookingError):
    default_message = "تغيّر سعر خدمة أو أكثر، راجع الطلب من جديد."


class InvalidBookingTransition(BookingError):
    default_message = "لا يمكن تغيير حالة الحجز بهذه الطريقة."


class DuplicateBookingError(BookingError):
    default_message = "يوجد طلب حجز نشط لهذه الخدمة في هذه المناسبة."






class BookingBusyError(BookingError):
    default_message = "النظام مشغول حالياً، حاول مرة أخرى بعد قليل."