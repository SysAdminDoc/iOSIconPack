package com.android.billingclient.api

// Play Billing is excluded from this build (see app/build.gradle). Frames'
// BillingViewModel still names these two interfaces as supertypes, and the
// dashboard loads that class on start-up even with billing off, so they have
// to exist. Nothing calls them.

interface BillingClientStateListener

interface PurchasesUpdatedListener
