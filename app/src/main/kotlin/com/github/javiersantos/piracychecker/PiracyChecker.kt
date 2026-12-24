package com.github.javiersantos.piracychecker

// PiracyChecker is excluded from this build (see app/build.gradle). The
// dashboard's getLicenseChecker() hook still returns this type, and
// MainActivity overrides the hook to return null, so no instance ever exists.

class PiracyChecker private constructor()
