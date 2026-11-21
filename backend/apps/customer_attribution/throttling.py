from rest_framework.throttling import AnonRateThrottle, UserRateThrottle


class ReferralAnonThrottle(AnonRateThrottle):
    scope = "referral"


class ReferralUserThrottle(UserRateThrottle):
    scope = "referral_user"
