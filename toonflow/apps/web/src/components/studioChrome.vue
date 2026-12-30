<template>
  <header class="studioTopbar" aria-label="工作台主导航">
    <div class="studioTopbarGroup">
      <button class="studioTopbarButton" type="button" @click="goHome()">
        <icon-arrow-left :size="15" aria-hidden="true" />
        返回创作
      </button>
      <span class="studioTopbarDivider" aria-hidden="true" />
      <button class="studioTopbarButton" :class="{ active: active === 'home' }" type="button" @click="goHome()">生成</button>
      <button class="studioTopbarButton" :class="{ active: active === 'canvas' }" type="button" @click="go('/workspace')">画布</button>
      <button class="studioTopbarButton" :class="{ active: active === 'workbench' }" type="button" @click="go('/original-workbench')">
        原创工作台
        <span class="studioTopbarBadge">九阶段</span>
      </button>
    </div>
    <div class="studioTopbarGroup">
      <span class="studioTopbarMeta">{{ studioTopbarNavLabel }}</span>
    </div>
  </header>

  <aside class="studioSidebar" aria-label="工作台侧栏">
    <div class="studioSidebarSection">创作空间</div>
    <button v-for="item in primaryItems" :key="item.key" class="studioNavItem" :class="{ active: active === item.key }" type="button" @click="activate(item)">
      <component :is="item.icon" :size="18" aria-hidden="true" />
      <span>{{ item.label }}</span>
    </button>
    <div class="studioSidebarDivider" aria-hidden="true" />
    <button v-for="item in toolItems" :key="item.key" class="studioNavItem" :class="{ active: active === item.key }" type="button" @click="activate(item)">
      <component :is="item.icon" :size="18" aria-hidden="true" />
      <span>{{ item.label }}</span>
      <span v-if="item.badge" class="studioTag hot">{{ item.badge }}</span>
    </button>
    <div class="studioSidebarFooter">
      <button class="studioNavItem" type="button" @click="go('/original-workbench')">
        <icon-cube :size="18" aria-hidden="true" />
        <span>原创工作台</span>
      </button>
    </div>
  </aside>
</template>

<script setup lang="ts">
import { computed } from "vue";
import { useRoute, useRouter } from "vue-router";
import { IconBuildingStore, IconCompass, IconCube, IconFolder, IconHome, IconLibraryPhoto, IconArrowLeft } from "@tabler/icons-vue";
import { studioTopbarNavLabel } from "./studioTopbarNav";

type NavItem = { key: string; label: string; icon: typeof IconHome; path: string; section?: string; badge?: string };

const router = useRouter();
const route = useRoute();
const active = computed(() => {
  if (route.path === "/original-workbench") return "workbench";
  if (route.path === "/workspace") return "canvas";
  const section = route.query.section;
  return typeof section === "string" ? section : "home";
});

const primaryItems: NavItem[] = [
  { key: "home", label: "创作", icon: IconHome, path: "/home" },
  { key: "projects", label: "项目", icon: IconFolder, path: "/home", section: "projects" },
  { key: "explore", label: "探索", icon: IconCompass, path: "/home", section: "explore" },
];

const toolItems: NavItem[] = [
  { key: "canvas", label: "画布", icon: IconCube, path: "/workspace", badge: "Hot" },
  { key: "assets", label: "资产和主体", icon: IconLibraryPhoto, path: "/home", section: "assets" },
  { key: "pluginMarket", label: "AI 工具", icon: IconBuildingStore, path: "/home", section: "pluginMarket" },
  { key: "trumanMap", label: "白模预演", icon: IconCube, path: "/home", section: "trumanMap" },
];

function go(path: string, section?: string) {
  void router.push(section ? { path, query: { section } } : path);
}

function goHome() {
  go("/home");
}

function activate(item: NavItem) {
  go(item.path, item.section);
}
</script>
