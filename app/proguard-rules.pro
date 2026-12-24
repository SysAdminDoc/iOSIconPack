# Blueprint icon pack - the library handles its own proguard configuration.

# Play Billing and PiracyChecker are excluded in app/build.gradle. Frames still
# refers to them from code this app never reaches (MainActivity keeps
# billingEnabled false and returns no license checker), so R8 must not treat
# the missing classes as an error.
-dontwarn com.android.billingclient.**
-dontwarn com.github.javiersantos.piracychecker.**

# Blueprint 2.6.0 marks RequestApp and RequestManagerResponse with @Parcelize.
# The annotation has binary retention and nothing loads it at run time; the
# Parcelable code was generated when Blueprint was compiled.
-dontwarn kotlinx.parcelize.Parcelize
