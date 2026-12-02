<script setup lang="ts">
import { LayoutText } from "~/enums/LayoutText";
import type { BreadcrumbItem } from "~/types/ui/BreadcrumbItem";

interface AppBreadcrumbsProps {
    items: BreadcrumbItem[];
    maxItems?: number;
}

const { items, maxItems = 3 } = defineProps<AppBreadcrumbsProps>();

const visibleItems = computed(() => items.slice(-maxItems));
</script>

<template>
    <nav :aria-label="LayoutText.BreadcrumbsLabel">
        <ol class="flex flex-wrap items-center gap-x-1.5 text-sm sm:gap-x-2 sm:text-base">
            <li
                v-for="(item, index) in visibleItems"
                :key="item.label"
                class="flex items-center gap-1.5 sm:gap-2"
            >
                <span v-if="index > 0" class="text-xs text-secondary sm:text-sm" aria-hidden="true">›</span>
                <NuxtLink
                    v-if="item.to"
                    :to="item.to"
                    class="inline-flex touch-target items-center text-primary underline underline-offset-4 hover:text-primary-dark"
                >
                    {{ item.label }}
                </NuxtLink>
                <span v-else class="font-bold" aria-current="page">{{ item.label }}</span>
            </li>
        </ol>
    </nav>
</template>
