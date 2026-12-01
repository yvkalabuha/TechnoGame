using System.Net;
using Singularity.MapBuilder;

namespace Singularity.MapBuilder.Tests;

/// <summary>Size limits and verify-before-cache for map downloads (audit C5, C6). No network: a stub handler answers.</summary>
public class DownloadLimitTests : IDisposable
{
    private readonly List<string> temps = [];

    public void Dispose()
    {
        foreach (var d in temps) if (Directory.Exists(d)) Directory.Delete(d, true);
    }

    private sealed class Stub(Func<HttpRequestMessage, HttpResponseMessage> answer) : HttpMessageHandler
    {
        protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken ct) => Task.FromResult(answer(request));
    }

    /// <summary>A body with no declared length that streams <c>total</c> zero bytes.</summary>
    private sealed class Endless(long total) : Stream
    {
        private long left = total;
        public override bool CanRead => true;
        public override bool CanSeek => false;
        public override bool CanWrite => false;
        public override long Length => throw new NotSupportedException();
        public override long Position { get => throw new NotSupportedException(); set => throw new NotSupportedException(); }
        public override void Flush() { }
        public bool Hang;
        public bool EofOk; // a body that ends at once (no declared length)
        public override async ValueTask<int> ReadAsync(Memory<byte> buffer, CancellationToken ct = default)
        {
            if (Hang) await Task.Delay(Timeout.Infinite, ct);
            return Read(buffer.Span);
        }
        public override int Read(Span<byte> buffer)
        {
            var tmp = new byte[buffer.Length];
            int n = Read(tmp, 0, tmp.Length);
            tmp.AsSpan(0, n).CopyTo(buffer);
            return n;
        }
        public override int Read(byte[] buffer, int offset, int count)
        {
            // Reaching the end means the caller read everything: the cap should have stopped it long before.
            if (left == 0 && EofOk) return 0;
            if (left == 0) throw new InvalidOperationException("body was read to the end");
            int n = (int)Math.Min(count, left);
            Array.Clear(buffer, offset, n);
            left -= n;
            return n;
        }
        public override long Seek(long offset, SeekOrigin origin) => throw new NotSupportedException();
        public override void SetLength(long value) => throw new NotSupportedException();
        public override void Write(byte[] buffer, int offset, int count) => throw new NotSupportedException();
    }

    private static HttpResponseMessage Streamed(long total) => new(HttpStatusCode.OK) { Content = new StreamContent(new Endless(total)) };

    private string TempDir()
    {
        var d = Path.Combine(Path.GetTempPath(), "dl-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(d);
        temps.Add(d);
        return d;
    }

    private static SourceLock Lock(string sha) => new() { Sources = { new SourceEntry { Id = "ne:test", Kind = "ne", Url = "http://test.invalid/x", Sha256 = sha } } };

    [Fact]
    public async Task Fetch_refuses_a_declared_length_over_the_limit()
    {
        var cache = TempDir();
        using var http = new HttpClient(new Stub(_ => new HttpResponseMessage(HttpStatusCode.OK) { Content = new ByteArrayContent(new byte[100]) }));
        await Assert.ThrowsAsync<InvalidDataException>(() => Sources.FetchAsync(Lock("00"), cache, false, http, maxBytes: 10));
        Assert.Empty(Directory.GetFiles(cache));
    }

    [Fact]
    public async Task Fetch_stops_a_body_without_length_at_the_limit()
    {
        var cache = TempDir();
        using var http = new HttpClient(new Stub(_ => Streamed(1_000_000)));
        var ex = await Assert.ThrowsAsync<InvalidDataException>(() => Sources.FetchAsync(Lock("00"), cache, false, http, maxBytes: 1000));
        Assert.Contains("over the limit", ex.Message);
        Assert.Empty(Directory.GetFiles(cache));
    }

    [Fact]
    public async Task Fetch_does_not_cache_a_download_with_a_wrong_hash()
    {
        var cache = TempDir();
        using var http = new HttpClient(new Stub(_ => new HttpResponseMessage(HttpStatusCode.OK) { Content = new ByteArrayContent(new byte[] { 1, 2, 3 }) }));
        await Assert.ThrowsAsync<InvalidDataException>(() => Sources.FetchAsync(Lock("00"), cache, false, http));
        Assert.Empty(Directory.GetFiles(cache));
    }

    [Fact]
    public async Task Fetch_caches_a_download_with_the_right_hash()
    {
        var cache = TempDir();
        var body = new byte[] { 1, 2, 3 };
        using var http = new HttpClient(new Stub(_ => new HttpResponseMessage(HttpStatusCode.OK) { Content = new ByteArrayContent(body) }));
        var lk = Lock(Sources.Sha(body));
        await Sources.FetchAsync(lk, cache, false, http);
        Assert.Equal(body, File.ReadAllBytes(Sources.CachePath(cache, lk.Sources[0])));
        Assert.Single(Directory.GetFiles(cache));
    }

    [Fact]
    public async Task Terrain_download_stops_at_the_limit_and_leaves_no_file()
    {
        var dir = TempDir();
        var path = Path.Combine(dir, "r.tif");
        using var http = new HttpClient(new Stub(_ => Streamed(1_000_000)));
        await Assert.ThrowsAsync<InvalidDataException>(() => TerrainSources.DownloadAsync(http, "http://test.invalid/r.tif", path, maxBytes: 1000));
        Assert.Empty(Directory.GetFiles(dir));
    }

    [Fact]
    public async Task Ohm_fetch_posts_and_stops_a_body_without_length_at_the_limit()
    {
        var cache = TempDir();
        using var http = new HttpClient(new Stub(r =>
        {
            Assert.Equal(HttpMethod.Post, r.Method);
            return Streamed(1_000_000);
        }));
        var lk = new SourceLock { Sources = { new SourceEntry { Id = "ohm:test", Kind = "ohm", Url = "http://test.invalid/api", Query = "[out:json];", Sha256 = "00" } } };
        await Assert.ThrowsAsync<InvalidDataException>(() => Sources.FetchAsync(lk, cache, false, http, maxBytes: 1000));
        Assert.Empty(Directory.GetFiles(cache));
    }

    [Fact]
    public async Task Range_request_reads_the_body_under_the_cap_not_buffered_whole()
    {
        using var http = new HttpClient(new Stub(_ => Streamed(1_000_000)));
        await Assert.ThrowsAsync<InvalidDataException>(() => TerrainSources.RangeAsync(http, "http://test.invalid/r.tif", 0, 1000));
    }

    [Theory]
    [InlineData("ne")]
    [InlineData("ohm")]
    public async Task Fetch_cancels_a_body_that_never_arrives(string kind)
    {
        var cache = TempDir();
        using var http = new HttpClient(new Stub(_ => new HttpResponseMessage(HttpStatusCode.OK) { Content = new StreamContent(new Endless(10) { Hang = true }) }));
        var lk = new SourceLock { Sources = { new SourceEntry { Id = kind + ":hang", Kind = kind, Url = "http://test.invalid/x", Query = "q", Sha256 = "00" } } };
        var run = Sources.FetchAsync(lk, cache, false, http, timeout: TimeSpan.FromMilliseconds(200));
        var done = await Task.WhenAny(run, Task.Delay(TimeSpan.FromSeconds(20)));
        Assert.Same(run, done);
        await Assert.ThrowsAnyAsync<OperationCanceledException>(() => run);
        Assert.Empty(Directory.GetFiles(cache));
    }

    [Fact]
    public async Task Terrain_complete_part_over_the_limit_is_deleted_not_promoted()
    {
        var dir = TempDir();
        var path = Path.Combine(dir, "r.tif");
        File.WriteAllBytes(path + ".part", new byte[1500]);
        using var http = new HttpClient(new Stub(_ =>
        {
            var c = new ByteArrayContent(Array.Empty<byte>());
            c.Headers.ContentRange = new System.Net.Http.Headers.ContentRangeHeaderValue(1500);
            return new HttpResponseMessage(HttpStatusCode.RequestedRangeNotSatisfiable) { Content = c };
        }));
        await Assert.ThrowsAsync<InvalidDataException>(() => TerrainSources.DownloadAsync(http, "http://test.invalid/r.tif", path, maxBytes: 1000));
        Assert.Empty(Directory.GetFiles(dir));
    }

    [Fact]
    public async Task Terrain_stale_part_is_deleted_when_the_server_ignores_range_and_the_file_is_too_big()
    {
        var dir = TempDir();
        var path = Path.Combine(dir, "r.tif");
        File.WriteAllBytes(path + ".part", new byte[100]);
        using var http = new HttpClient(new Stub(_ => new HttpResponseMessage(HttpStatusCode.OK) { Content = new ByteArrayContent(new byte[2000]) }));
        await Assert.ThrowsAsync<InvalidDataException>(() => TerrainSources.DownloadAsync(http, "http://test.invalid/r.tif", path, maxBytes: 1000));
        Assert.Empty(Directory.GetFiles(dir));
    }

    [Fact]
    public async Task Terrain_resume_over_the_limit_deletes_the_part_file()
    {
        var dir = TempDir();
        var path = Path.Combine(dir, "r.tif");
        File.WriteAllBytes(path + ".part", new byte[500]);
        using var http = new HttpClient(new Stub(_ =>
        {
            var c = new ByteArrayContent(new byte[600]);
            c.Headers.ContentRange = new System.Net.Http.Headers.ContentRangeHeaderValue(500, 1099, 1100);
            return new HttpResponseMessage(HttpStatusCode.PartialContent) { Content = c };
        }));
        await Assert.ThrowsAsync<InvalidDataException>(() => TerrainSources.DownloadAsync(http, "http://test.invalid/r.tif", path, maxBytes: 1000));
        Assert.Empty(Directory.GetFiles(dir));
    }

    [Fact]
    public async Task Terrain_empty_resume_without_length_does_not_promote_an_oversized_part()
    {
        var dir = TempDir();
        var path = Path.Combine(dir, "r.tif");
        File.WriteAllBytes(path + ".part", new byte[1500]);
        using var http = new HttpClient(new Stub(_ =>
        {
            var c = new StreamContent(new Endless(0) { EofOk = true }); // non-seekable: no Content-Length
            c.Headers.ContentRange = new System.Net.Http.Headers.ContentRangeHeaderValue(1500, 1599, 1600);
            return new HttpResponseMessage(HttpStatusCode.PartialContent) { Content = c };
        }));
        await Assert.ThrowsAsync<InvalidDataException>(() => TerrainSources.DownloadAsync(http, "http://test.invalid/r.tif", path, maxBytes: 1000));
        Assert.Empty(Directory.GetFiles(dir));
    }

    [Fact]
    public void Temp_directories_are_removed_on_dispose()
    {
        var d = TempDir();
        File.WriteAllText(Path.Combine(d, "x"), "x");
        Dispose();
        Assert.False(Directory.Exists(d));
    }

    [Fact]
    public void Tiff_block_with_a_huge_claimed_size_is_refused_before_reading()
    {
        var file = TerrainTests.MakeTiff(8, 8, new int[64], 8, false, 8, false, false);
        var img = TiffImage.Open((o, n) => file.AsSpan((int)o, n).ToArray());
        img.Counts[0] = TiffImage.MaxBlockBytes + 1;
        Assert.Throws<InvalidDataException>(() => img.ReadBlock(0));
    }
}
