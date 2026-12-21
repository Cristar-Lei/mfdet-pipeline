<template>
  <header class="topbar">
    <div class="topbar-inner">
      <a class="brand" href="/" aria-label="返回磁痕检验台">
        <span class="brand-mark" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="square">
            <path d="M5 4v8a7 7 0 0 0 14 0V4h-4v8a3 3 0 0 1-6 0V4z" />
            <path d="M5 7h4M15 7h4" />
          </svg>
        </span>
        <span class="brand-copy">
          <strong>MFDet</strong>
          <span>磁痕检验台</span>
        </span>
      </a>
      <div class="top-meta" aria-label="系统状态">
        <span class="signal" />
        <span>本地推理</span>
        <span class="divider" />
        <span>ResNet-50 · 6 类表面缺陷</span>
      </div>
    </div>
  </header>
</template>
